"""Turner S54 air domain. All construction coordinates are in mm; x increases from cylinder 1."""
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from scipy.ndimage import label
from skimage.measure import marching_cubes

PITCH = 91.0
CENTERS = 47.5 + PITCH * np.arange(6)
LENGTH = 170.0
MOUTH_R, THROAT_R = 35., 26.
# An uncalibrated approximately 9-degree rise from the throttle towards the lip.
RISE = 26.
RUN = np.sqrt(LENGTH**2 - RISE**2)
LIP_Z = 22.
INLET_X = -105.
INLET_Y = -120.
# Filter gasket outside 550 x 190; clear outline inset and clipped at the rear/lower corner.
FRAME = 8.
def rounded_polygon(corners, trim):
    """Tangent quadratic fillets, sampled for a convex half-plane intersection."""
    pieces=[]
    for i,point in enumerate(corners):
        prev,nxt=corners[i-1]-point,corners[(i+1)%len(corners)]-point
        a=point+prev*min(.35,trim/np.linalg.norm(prev))
        b=point+nxt*min(.35,trim/np.linalg.norm(nxt))
        t=np.linspace(0,1,7)[:,None]
        pieces.extend((1-t)**2*a+2*t*(1-t)*point+t*t*b)
    return np.array(pieces)

SEAT = rounded_polygon(np.array([[12,95],[537,95],[550,82],[550,-54],[516,-90],[503,-95],
                                 [15,-95],[0,-80],[0,80]],float),10.)

def polygon_inside(x, z, outline, inset=0.):
    result = True
    for a, b in zip(outline, np.roll(outline, -1, axis=0)):
        dx, dz = b-a
        result = result & ((z-a[1])*dx - (x-a[0])*dz <= -inset*np.hypot(dx,dz))
    return result

def feed_section(x):
    """Rounded cross-sections lofted along x; final manifold wall opens onto the x-z filter plane."""
    stations = [-105,-82,-38,0,70,220,390,510,550,563]
    def interp(vals):
        return np.interp(x, stations, vals)
    return (interp([-120,-119,-107,-74,-56,-42,-28,-18,-10,-4]),
            interp([95,91,96,101,99,89,73,61,55,23]),
            interp([95,91,94,98,101,104,103,97,90,50]),
            interp([2,2,2.4,3.6,4.2,5,5,5,4,3]))

def funnel(s):
    t = np.clip(s/RUN, 0, 1)
    return THROAT_R + (MOUTH_R-THROAT_R)*(1-t)**5, LIP_Z-RISE*t

def back(x, z, gap):
    return gap + 148 - 8*((x-275)/285)**2 - 6*(z/105)**2

def body(x,y,z,gap):
    fraction = np.clip(y/(gap+148),0,1)
    # The port-side shell is longer than the filter frame. Radiused corners.
    hw = 284 - 6*fraction
    hh = 102 - 14*fraction - 6*np.clip((x-390)/170,0,1)
    return (((abs((x-275)/hw)**9 + abs((z+3*fraction)/hh)**9) <= 1)
            & (y>=0) & (y<=back(x,z,gap)))

def regions(x,y,z,gap):
    """1 = inlet, 2 = common chamber, 3..8 = six trumpet bores, 0 = solid/exterior."""
    cy, ry, rz, exponent = feed_section(x)
    upstream = ((x>=INLET_X)&(x<563)&(y<0) &
                ((abs((y-cy)/ry)**exponent + abs(z/rz)**exponent)<=1))
    chamber = body(x,y,z,gap)
    # Preserve the frame on both sides of the joint, even for coarser meshes.
    clear = polygon_inside(x,z,SEAT,FRAME)
    upstream &= (y < -6) | clear
    chamber &= (y >= 6) | clear
    t = y-gap
    r, cz = funnel(t)
    dx = (x-CENTERS[0]+PITCH/2)%PITCH - PITCH/2
    idx = np.rint((x-CENTERS[0])/PITCH).astype(int)
    active = (idx>=0)&(idx<6)&(t>=0)&(t<RUN)
    radial2 = dx**2 + (z-cz)**2
    chamber &= ~(active & (radial2 < (r+4.5)**2))
    for rod_x in (184.,366.):
        chamber &= ((x-rod_x)**2 + (y-(gap+10))**2 >= 7.**2)
    tags = np.where(upstream,1,np.where(chamber,2,0)).astype(np.uint8)
    return np.where(active & (radial2<r*r), 3+idx, tags).astype(np.uint8)

@dataclass
class Grid:
    h: float
    gap: float
    axes: tuple
    tags: np.ndarray

    @classmethod
    def make(cls,h,gap):
        axes = tuple(start + (np.arange(int(np.ceil((end-start)/h)))+.5)*h
                     for start,end in ((INLET_X,570.),(-np.ceil(232/h)*h,gap+RUN+12),(-np.ceil(116/h)*h,116.)))
        tags = regions(*np.ix_(*axes),gap)
        return cls(h,gap,axes,tags)

    def network(self):
        """Cut at the six mouth planes; their bores are delivered separately for a 1D connection."""
        mask = (self.tags==1)|(self.tags==2)
        if label(mask)[1] != 1:
            raise ValueError("Disconnected acoustic fluid")
        cells = np.column_stack(np.where(mask))
        ids = np.full(mask.shape,-1,dtype=np.int32)
        ids[mask] = np.arange(len(cells))
        duct = self.tags[mask]==1
        pairs = []
        for axis in range(3):
            lo, hi = [slice(None)]*3, [slice(None)]*3
            lo[axis],hi[axis]=slice(None,-1),slice(1,None)
            a,b=ids[tuple(lo)],ids[tuple(hi)]
            usable=(a>=0)&(b>=0)
            pairs.append(np.column_stack([a[usable],b[usable]]))
        edges=np.vstack(pairs)
        filter_edge=duct[edges[:,0]] != duct[edges[:,1]]
        ports=[ids[0][ids[0]>=0]]
        x,y,z = self.axes
        j = np.flatnonzero(y<self.gap)[-1]
        for cx in CENTERS:
            disk=((x[:,None]-cx)**2 + (z[None,:]-LIP_Z)**2 < MOUTH_R**2)
            cut=(ids[:,j,:]>=0)&(self.tags[:,j+1,:]>=3)&disk
            ports.append(ids[:,j,:][cut])
        if not all(len(port)>0 for port in ports) or not filter_edge.any():
            raise ValueError("Missing port or filter")
        return cells,ids,edges,filter_edge,duct,ports

    def volumes(self):
        liters=np.bincount(self.tags.ravel(),minlength=9)*self.h**3/1e6
        return dict(inlet_L=liters[1],plenum_free_L=liters[2],funnel_L=liters[3:].tolist(),
                    postfilter_including_funnels_L=liters[2:].sum(),whole_L=liters[1:].sum())

def write_stl(path, grid):
    from struct import pack
    # Pad closed cut planes at inlet and throttle ends. Lewiner resolves ambiguous cubes.
    air=np.pad((grid.tags>0).astype(np.uint8),1)
    vertices, faces, _, _ = marching_cubes(air,level=.5,spacing=(grid.h,)*3,
                                            gradient_direction="ascent", allow_degenerate=False)
    vertices += np.array([a[0]-grid.h for a in grid.axes])
    tri=vertices[faces]
    normals=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    signed6=np.einsum('ij,ij->',tri[:,0].astype(float),normals.astype(float))
    if signed6<0:
        tri=tri[:,[0,2,1]]
        normals=-normals
    normals /= np.linalg.norm(normals,axis=1)[:,None]
    data=np.empty(len(tri),dtype=[("values","<f4",(12,)),("flags","<u2")])
    data["values"]=np.column_stack([normals,tri.reshape(-1,9)])
    data["flags"]=0
    with Path(path).open("wb") as f:
        f.write(b"Turner approximate air volume | units mm".ljust(80,b" ")+pack("<I",len(tri)))
        data.tofile(f)
    e=np.sort(np.vstack([faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]]),axis=1)
    counts=np.unique(e,axis=0,return_counts=True)[1]
    return {"triangles":len(tri),"non_two_face_edges":int(np.count_nonzero(counts!=2)),
            "signed_volume_abs_L":abs(signed6)/6e6}

