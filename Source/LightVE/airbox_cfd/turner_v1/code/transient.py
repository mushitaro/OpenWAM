"""Short compressible check about a finite-flow solution; paired unforced run removes startup drift."""
from pathlib import Path
import re
import numpy as np
from geometry import Grid
from mean_flow import RHO, field, PORTS, PATCHES, write, run_foam, mesh
from acoustics import pulse

def run_pair(out,reuse_control=False):
    h=10
    g=Grid.make(h,45)
    source=out/"RANS_10mm_3Ls_equalQ"/"350"
    cells,_,_,_,_,ports=g.network()
    p0=field((source/"p").read_text(),"internalField",False,len(cells))
    u0=field((source/"U").read_text(),"internalField",True,len(cells))
    traces=[]
    dt=9e-6
    nsteps=160
    times=np.arange(nsteps+1)*dt
    stimulus=pulse(times,0,.00070,.001)
    for amplitude in [0,1]:
        case=out/("transient_pulse3" if amplitude else "transient_control")
        if not (reuse_control and amplitude==0 and (case/"rhoPimpleFoam.log").read_text().strip().endswith("End")):
            case.mkdir()
            mesh(case,g)
            (case/"0").mkdir(); (case/"system").mkdir()
            for key,dim,internal in [("p","1 -1 -2 0 0 0 0",101325+RHO*p0),
                                     ("T","0 0 0 1 0 0 0",np.full(len(cells),293.15)),
                                     ("U","0 1 -1 0 0 0 0",u0)]:
                scalar=key!="U"
                kind="scalar" if scalar else "vector"
                initial=("\n".join("%.10g"%v for v in internal) if scalar else
                         "\n".join("(%g %g %g)"%tuple(v) for v in internal))
                bc=[]
                for i,name in enumerate(PATCHES):
                    if name.startswith("filter"):
                        val="cyclic;"
                        if key=="p":
                            val=f"porousBafflePressure; patchType cyclic; D {40/(RHO*1.52e-5*.020)}; I 0; length .020; uniformJump true; jump uniform 0; value uniform 101325;"
                    elif key in ("p","T"):
                        val="zeroGradient;"
                        if key=="T" and i==0: val="fixedValue; value uniform 293.15;"
                    elif name=="walls": val="noSlip;"
                    else:
                        area=len(ports[i])*(h/1000)**2
                        if i==3 and amplitude:
                            table=" ".join(f"({t:.10g} (0 {(q+.003)/area:.10g} 0))" for t,q in zip(times,stimulus))
                            val="uniformFixedValue; uniformValue table ("+table+");"
                        elif i==0: val=f"fixedValue; value uniform ({.018/area} 0 0);"
                        else: val=f"fixedValue; value uniform (0 {.003/area} 0);"
                    bc.append(name+" {type "+val+"}")
                write(case/"0"/key,"volScalarField" if scalar else "volVectorField",f"dimensions [{dim}];\n"+
                      f"internalField nonuniform List<{kind}> {len(cells)} (\n{initial}\n);\nboundaryField {{\n"+"\n".join(bc)+"\n}")
            write(case/"system/controlDict","dictionary",f"""application rhoPimpleFoam; startFrom startTime; startTime 0;
stopAt endTime; endTime {nsteps*dt:.9f}; deltaT {dt}; adjustTimeStep no; writeControl timeStep;
writeInterval 4; writeFormat binary; writePrecision 12; timePrecision 9; runTimeModifiable false;""")
            write(case/"system/fvSchemes","dictionary","""ddtSchemes {default Euler;}
gradSchemes {default cellLimited Gauss linear 1;}
    divSchemes {default none; div(phi,U) Gauss upwind; div(phi,h) Gauss upwind; div(phi,K) Gauss upwind;
div(((rho*nuEff)*dev2(T(grad(U))))) Gauss linear; div(((muEff*dev2(T(grad(U)))))) Gauss linear;
div(phiv,p) Gauss upwind; div(phi,Ekp) Gauss upwind; div(phi,epsilon) Gauss upwind;}
laplacianSchemes {default Gauss linear orthogonal;} interpolationSchemes {default linear;}
snGradSchemes {default orthogonal;} wallDist {method meshWave;}""")
            write(case/"system/fvSolution","dictionary","""solvers { "(p|pFinal)" {solver PCG; preconditioner DIC; relTol 0; tolerance 1e-10;}
"(U|h|rho|UFinal|hFinal|rhoFinal)" {solver smoothSolver; smoother symGaussSeidel; tolerance 1e-10; relTol 0;}}
PIMPLE {nOuterCorrectors 1; nCorrectors 2; nNonOrthogonalCorrectors 0; momentumPredictor yes;}""")
            write(case/"constant/turbulenceProperties","dictionary","simulationType laminar;")
            write(case/"constant/thermophysicalProperties","dictionary","""thermoType {type hePsiThermo; mixture pureMixture;
transport const; thermo hConst; equationOfState perfectGas; specie specie; energy sensibleEnthalpy;}
mixture {specie {molWeight 28.965;} thermodynamics {Cp 1005; Hf 0;}
transport {mu 1.824e-5; Pr 0.71;}}""")
            run_foam(case,"checkMesh",30)
            run_foam(case,"rhoPimpleFoam",80)
        series=[]
        for t in times[4::4]:
            raw=(case/format(t,".9g")/"p").read_bytes()
            match=re.search(rb"internalField\s+nonuniform\s+List<scalar>\s+(\d+)\s*\(",raw)
            if not match or int(match[1])!=len(cells) or b"LSB;label=32;scalar=64" not in raw[:1024]:
                raise ValueError("Unexpected pressure field format")
            pressure=np.frombuffer(raw,dtype="<f8",count=len(cells),offset=match.end())
            series.append([np.mean(pressure[ids]) for ids in ports])
        traces.append(np.array(series))
    delta=traces[1]-traces[0]
    acoustic=np.genfromtxt(out/"gap45_h10_r40_pulse.csv",delimiter=",",skip_header=1)[3:nsteps:4,2:]
    np.savetxt(out/"compressible_check.csv",np.column_stack([times[4::4],delta,acoustic]),delimiter=",",
               header="t_s,"+",".join(prefix+k for prefix in ("CFD_","acoustic_") for k in PORTS),comments="")
    return {"time_ms":times[-1]*1000,"dt_s":dt,"mean_per_mouth_Ls":3,"added_peak_Ls":1,
            "CFD_min_Pa":delta[:,1:].min(axis=0).tolist(),"acoustic_min_Pa":acoustic[:,1:].min(axis=0).tolist(),
            "rms_difference_Pa":np.sqrt(np.mean((delta[:,1:]-acoustic[:,1:])**2,axis=0)).tolist()}

