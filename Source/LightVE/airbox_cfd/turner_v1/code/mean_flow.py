"""Generate closed-mouth-plane OpenFOAM cases from the same tagged Cartesian cells as acoustics."""
import os
from pathlib import Path
import re
import subprocess
import numpy as np

RHO, NU = 1.20, 1.52e-5
PORTS = ["inlet"] + [f"mouth{i}" for i in range(1,7)]
PATCHES = PORTS + ["walls","filterUp","filterDown"]

def header(cls, name):
    return f"FoamFile\n{{ version 2.0; format ascii; class {cls}; object {name}; }}\n"

def write(path,cls,content):
    path.write_text(header(cls,path.name)+content,encoding="ascii")

def write_list(path,cls,rows):
    rows=list(rows)
    write(path,cls,f"{len(rows)}\n(\n"+"\n".join(rows)+"\n)\n")

def mesh(case, grid):
    cells,ids,_,_,duct,ports=grid.network()
    d=case/"constant/polyMesh"
    d.mkdir(parents=True)
    shape=np.array(grid.tags.shape)+1
    corner_id=np.arange(np.prod(shape)).reshape(shape)
    internal=[]
    boundary=[[] for _ in PATCHES]
    normals=[[(0,0,0),(0,1,0),(0,1,1),(0,0,1)],
             [(0,0,0),(0,0,1),(1,0,1),(1,0,0)],
             [(0,0,0),(1,0,0),(1,1,0),(0,1,0)]]
    port_index=np.full(len(cells),-1,int)
    for i,port in enumerate(ports):
        port_index[port]=i
    for axis in range(3):
        for sign in (-1,1):
            dirs=np.eye(3,dtype=int)[axis]
            nbr=cells+dirs*sign
            valid=np.all((nbr>=0)&(nbr<np.array(ids.shape)),axis=1)
            neighbor=np.full(len(cells),-1)
            neighbor[valid]=ids[tuple(nbr[valid].T)]
            active=(neighbor<0)|(sign>0)
            owner=np.flatnonzero(active)
            base=cells[owner]+(dirs if sign>0 else 0)
            poly=np.stack([corner_id[tuple((base+offset).T)] for offset in normals[axis]],axis=1)
            if sign<0: poly=poly[:,::-1]
            for own,nb,face in zip(owner,neighbor[active],poly):
                if nb>=0 and duct[own]!=duct[nb]:
                    if axis!=1 or not duct[own]: raise ValueError("Unexpected filter orientation")
                    boundary[-2].append((own,face))
                    boundary[-1].append((nb,face[[0,3,2,1]]))
                elif nb>=0:
                    internal.append((own,nb,face))
                else:
                    tag=port_index[own]
                    at_port=(tag==0 and axis==0 and sign<0) or (tag>0 and axis==1 and sign>0)
                    boundary[tag if at_port else len(PORTS)].append((own,face))
    internal.sort(key=lambda row:(row[0],row[1]))
    face_arr=np.array([f for _,_,f in internal]+[f for b in boundary for _,f in b])
    used,remap=np.unique(face_arr,return_inverse=True)
    faces=remap.reshape(face_arr.shape)
    xyz=np.stack(np.unravel_index(used,shape),axis=1)*grid.h+np.array([a[0] for a in grid.axes])-grid.h/2
    write_list(d/"points","vectorField",("(%g %g %g)"%tuple(v/1000) for v in xyz))
    write_list(d/"faces","faceList",("4(%d %d %d %d)"%tuple(f) for f in faces))
    write_list(d/"owner","labelList",(str(i) for i in [r[0] for r in internal]+[i for b in boundary for i,_ in b]))
    write_list(d/"neighbour","labelList",(str(r[1]) for r in internal))
    start=len(internal)
    lines=[]
    for name,items in zip(PATCHES,boundary):
        kind="wall" if name=="walls" else "patch"
        if name.startswith("filter"):
            other="filterDown" if name=="filterUp" else "filterUp"
            kind=f"cyclic; neighbourPatch {other}; transform noOrdering"
        lines.append(f"{name}\n{{ type {kind}; nFaces {len(items)}; startFace {start}; }}")
        start+=len(items)
    write_list(d/"boundary","polyBoundaryMesh",lines)
    return [np.array([i for i,_ in b]) for b in boundary[:len(PORTS)]]

def setup(case,grid,q,resistance,iterations=300,free_split=False):
    case.mkdir(exist_ok=False)
    owners=mesh(case,grid)
    for sub in ["system","0"]: (case/sub).mkdir()
    s=case/"system"
    write(s/"controlDict","dictionary",f"""application simpleFoam; startFrom startTime; startTime 0;
stopAt endTime; endTime {iterations}; deltaT 1; writeControl timeStep; writeInterval 50;
purgeWrite 2; writeFormat ascii; writePrecision 10; runTimeModifiable false;
""")
    write(s/"fvSchemes","dictionary","""ddtSchemes {default steadyState;}
gradSchemes {default cellLimited Gauss linear 1;}
divSchemes {default none; div(phi,U) bounded Gauss upwind; div(phi,k) bounded Gauss upwind;
div(phi,omega) bounded Gauss upwind; div((nuEff*dev2(T(grad(U))))) Gauss linear;}
laplacianSchemes {default Gauss linear orthogonal;} interpolationSchemes {default linear;}
snGradSchemes {default orthogonal;} wallDist {method meshWave;}
""")
    write(s/"fvSolution","dictionary","""solvers {
p {solver GAMG; tolerance 1e-8; relTol 0.03; smoother GaussSeidel;}
"(U|k|omega)" {solver smoothSolver; smoother symGaussSeidel; tolerance 1e-8; relTol 0.05;}}
SIMPLE {nNonOrthogonalCorrectors 0; consistent no; pRefCell 0; pRefValue 0;}
relaxationFactors {fields {p 0.35;} equations {U 0.65; k 0.55; omega 0.55;}}
""")
    write(case/"constant/transportProperties","dictionary",f"transportModel Newtonian; nu [0 2 -1 0 0 0 0] {NU};")
    write(case/"constant/turbulenceProperties","dictionary","simulationType RAS; RAS {RASModel kOmegaSST; turbulence on; printCoeffs off;}")
    darcy=resistance/(RHO*NU*.020)
    for name,dims,internal in [("p","0 2 -2","0"),("U","0 1 -1","(0 0 0)"),
                               ("k","0 2 -2","0.002"),("omega","0 0 -1","8"),("nut","0 2 -1","0")]:
        patches=[]
        for i,p in enumerate(PATCHES):
            wall=p=="walls"
            if p.startswith("filter"):
                if name=="p" and resistance:
                    bc=f"porousBafflePressure; patchType cyclic; D {darcy}; I 0; length 0.020; uniformJump true; jump uniform 0; value uniform 0;"
                else: bc="cyclic;"
            elif name=="p":
                bc="zeroGradient;" if wall else "fixedFluxPressure; value uniform 0;"
                if free_split and i in range(1,7): bc="fixedValue; value uniform 0;"
            elif name=="U":
                if wall: bc="noSlip;"
                elif i==0: bc=f"fixedValue; value uniform ({6*q/(len(owners[0])*(grid.h*.001)**2):.12g} 0 0);"
                elif free_split: bc="inletOutlet; inletValue uniform (0 0 0); value uniform (0 0 0);"
                else: bc=f"fixedValue; value uniform (0 {q/(len(owners[i])*(grid.h*.001)**2):.12g} 0);"
            elif wall:
                bc={"k":"kqRWallFunction","omega":"omegaWallFunction","nut":"nutkWallFunction"}[name]+f"; value uniform {internal};"
            elif name=="nut": bc="calculated; value uniform 0;"
            elif i==0: bc=f"fixedValue; value uniform {internal};"
            else: bc="zeroGradient;"
            patches.append(p+" {type "+bc+"}")
        cls="volVectorField" if name=="U" else "volScalarField"
        write(case/"0"/name,cls,f"dimensions [{dims} 0 0 0 0]; internalField uniform {internal};\nboundaryField {{\n"+"\n".join(patches)+"\n}")
    return owners

def run_foam(case, exe="simpleFoam", timeout=85):
    case=Path(case).resolve()
    if os.name=="nt":
        path="/mnt/"+case.drive[0].lower()+case.as_posix()[2:]
        # A normal OpenFOAM shell is supported as well as a user-local unpacked Ubuntu package.
        command='''root="$HOME/.cache/openwam-tools/foam1912/install/usr"
if [ -x "$root/bin/simpleFoam" ]; then
 export WM_PROJECT_DIR="$root/share/openfoam" FOAM_ETC="$root/share/openfoam/etc"
 export LD_LIBRARY_PATH="$root/lib/dummy:$root/lib:$root/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}"
 export PATH="$root/bin:$PATH"
fi
exec timeout "$3" "$1" -case "$2"'''
        argv=["wsl","-d","Ubuntu","--","bash","-s","--",exe,path,str(timeout)]
    else:
        command=""
        argv=[exe,"-case",str(case)]
    with (case/(exe+".log")).open("wb") as log:
        subprocess.run(argv,input=command.encode(),stdout=log,stderr=subprocess.STDOUT,timeout=timeout+10,check=True)
    if exe=="checkMesh" and "Mesh OK." not in (case/(exe+".log")).read_text():
        raise ValueError("OpenFOAM mesh check failed")

def field(text,key,vector,size):
    pat=r"\b"+key+r"\s+(uniform|nonuniform)\s+(?:List<\w+>\s+\d+\s*)?([^;]+);"
    match=re.search(pat,text)
    if not match: return None
    values=np.fromstring(match[2].replace("("," ").replace(")"," "),sep=" ")
    if vector: values=values.reshape(-1,3)
    if match[1]=="uniform": values=np.repeat(values,size,axis=0)
    if len(values)!=size: raise ValueError("Unexpected OpenFOAM field count")
    return values

def read_case(case,owners,h,ncells):
    results=[]
    for t in sorted((int(d.name) for d in case.iterdir() if d.is_dir() and d.name.isdecimal() and d.name!="0")):
        base=case/str(t)
        totals=[]; fluxes=[]
        boundary={}
        for key in ("p","U"):
            data=(base/key).read_text(encoding="ascii")
            internal=field(data,"internalField",key=="U",ncells)
            boundary[key]=[]
            for name,idx in zip(PATCHES,owners):
                patch=re.search(r"\b"+name+r"\s*\{([^}]*)\}",data,re.S)[1]
                values=field(patch,"value",key=="U",len(idx))
                boundary[key].append(internal[idx] if values is None else values)
        phi=(base/"phi").read_text(encoding="ascii")
        for i,(p,u) in enumerate(zip(boundary["p"],boundary["U"])):
            patch=re.search(r"\b"+PORTS[i]+r"\s*\{([^}]*)\}",phi,re.S)[1]
            flux=field(patch,"value",False,len(u))
            fluxes.append(float(flux.sum()))
            totals.append(float(RHO*np.average(p+.5*(u*u).sum(axis=1),weights=flux)))
        results.append({"iteration":t,"outward_m3s":fluxes,"loss_Pa":(totals[0]-np.array(totals[1:])).tolist(),
                        "flux_imbalance_ratio":abs(sum(fluxes))/sum(fluxes[1:])})
    return results

