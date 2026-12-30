"""Register independent perspective views against hand-picked features (pixel coords in original screenshots)."""
import hashlib
from pathlib import Path
import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from scipy.optimize import least_squares
from geometry import (CENTERS, PITCH, RUN, LIP_Z, THROAT_R, MOUTH_R, FRAME, SEAT,
                      INLET_X, INLET_Y, back, feed_section, funnel)

TIMES=["090038","090024","090012","085951","085940","085914","085906","085900","085852"]
COLORS={"inlet":"#ffb851","filter":"#16ead4","lip":"#39afff","outlet":"#f964a8","rod":"#b6ee58","shell":"#e7ecf5"}

def ring(x,y,z,r):
    theta=np.linspace(0,2*np.pi,101)
    return np.column_stack([x+r*np.cos(theta),np.full(len(theta),y),z+r*np.sin(theta)])

def lines(gap):
    for i,x in enumerate(CENTERS):
        for side,y,rad,z in [("lip",gap,MOUTH_R,LIP_Z),("outlet",gap+RUN,THROAT_R,funnel(RUN)[1])]:
            yield side,ring(x,y,z,rad)
    for x in [184,366]:
        for side in [-7,7]:
            yield "rod",np.array([[x+side,gap+10,-97],[x+side,gap+10,98]])
    yield "filter",np.column_stack((np.r_[SEAT[:,0],SEAT[0,0]],np.zeros(len(SEAT)+1),
                                  np.r_[SEAT[:,1],SEAT[0,1]]))
    theta=np.linspace(0,2*np.pi,101)
    yield "inlet",np.column_stack([np.full(len(theta),INLET_X),INLET_Y+95*np.cos(theta),95*np.sin(theta)])
    for z in (-75,75):
        x=np.linspace(0,550,90)
        yield "shell",np.column_stack([x,back(x,z,gap),np.full(len(x),z)])

def landmarks(gap):
    pts={f"L{i+1}":(x,gap,LIP_Z) for i,x in enumerate(CENTERS)}
    pts.update({f"T{i+1}":(x,gap+RUN,funnel(RUN)[1]) for i,x in enumerate(CENTERS)})
    pts.update({"R1":(184,gap+10,-97),"R2":(366,gap+10,-97),
                "R1top":(184,gap+10,98),"R2top":(366,gap+10,98),
                "Ftl":(12,0,95),"Ftr":(537,0,95),"Fbl":(15,0,-95),"Fbr":(516,0,-90),
                "I":(INLET_X,INLET_Y,0),"B1":(1,back(1,-75,gap),-75),
                "B6":(548,back(548,-75,gap),-75)})
    return pts

# Coordinates are manually identified image features. qa names were excluded from camera fitting.
VIEWS={
 "085940":("05   Transparent drawing",{
    "L1":(450,524),"L2":(630,513),"L3":(812,501),"L4":(994,488),"L5":(1178,472),"L6":(1364,457),
    "R1top":(708,358),"R2top":(1067,328),"R1":(731,803),"R2":(1106,769),
    "T1":(430,449),"T2":(615,432),"T4":(982,402),"T6":(1353,373),
    "I":(323,872),"Ftl":(383,470),"Ftr":(1193,430),"Fbr":(1190,784)},["L3","L5","Fbr","Ftr"]),
 "090024":("02   Open plenum",{
    "L2":(424,574),"L3":(652,592),"L4":(804,596),"L5":(924,593),"L6":(1005,593),
    "R1":(525,1110),"R2":(813,1070),"Ftr":(1181,492),"Fbr":(1168,1052)},["L3","L5"]),
 "085900":("08   Throttle side",{
    "T1":(939,783),"T2":(1040,737),"T3":(1131,684),"T4":(1207,637),"T5":(1276,603),"T6":(1344,558),
    "I":(388,531),"B1":(883,878),"B6":(1350,606)},["T3","T5"])}

def fit_camera(points, picked, check, size):
    keys=[k for k in picked if k not in check]
    world=np.array([points[k] for k in keys],float)
    target=np.array([picked[k] for k in keys],float)
    cx,cy=np.array(size)/2
    def project(params,xyz):
        rot,trans=params[:3],params[3:6]
        f=np.exp(params[6])*size[0]
        camera=xyz@cv2.Rodrigues(rot)[0].T+trans
        return camera[:,:2]/camera[:,2:]*f+[cx,cy]
    candidates=[]
    for scale in (1.,2.,5.):
        focal=size[0]*scale
        K=np.array([[focal,0,cx],[0,focal,cy],[0,0,1.]])
        ok,r,t=cv2.solvePnP(world,target,K,None,flags=cv2.SOLVEPNP_SQPNP)
        if not ok: continue
        initial=np.r_[r.ravel(),t.ravel(),np.log(scale)]
        sol=least_squares(lambda v:(project(v,world)-target).ravel(),initial,
                          bounds=(np.r_[np.full(6,-np.inf),np.log(.55)],np.r_[np.full(6,np.inf),np.log(12.)]),
                          max_nfev=600,x_scale="jac",loss="soft_l1",f_scale=18)
        if np.all((world@cv2.Rodrigues(sol.x[:3])[0].T+sol.x[3:6])[:,2]>0):
            candidates.append(sol)
    sol=min(candidates,key=lambda s:s.cost)
    distances={k:float(np.linalg.norm(project(sol.x,np.array([points[k]]))[0]-picked[k])) for k in picked}
    return lambda xyz:project(sol.x,xyz),{"rvec_tvec_log_focal_over_width":sol.x.tolist(),"picked_px":picked,
            "withheld":check,"error_px":distances,"fit_rms_px":float(np.mean([distances[k]**2 for k in keys])**.5),
            "withheld_rms_px":float(np.mean([distances[k]**2 for k in check])**.5)}

def inspect_photos(out,photo_dir,gap):
    photos={t:next(photo_dir.glob(f"*2026-11-23 {t}.png")) for t in TIMES}
    stats={"sources":{t:{"path":str(p),"sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for t,p in photos.items()}}
    points=landmarks(gap)
    fig,axs=plt.subplots(1,3,figsize=(16,5.0))
    fig.subplots_adjust(left=.008,right=.992,bottom=.12,top=.86,wspace=.025)
    for ax,(time,(title,picked,check)) in zip(axs,VIEWS.items()):
        with Image.open(photos[time]) as im:
            rgb=np.array(im.convert("RGB"))
            proj,stats[time]=fit_camera(points,picked,check,im.size)
        ax.imshow(rgb)
        for kind,line in lines(gap):
            if time=="090024" and kind not in ("lip","rod","filter"): continue
            if time=="085900" and kind not in ("outlet","inlet","shell"): continue
            pix=proj(line)
            ax.plot(*pix.T,color=COLORS[kind],lw=.95,alpha=.95)
        for k in check:
            observed=np.array(picked[k]); predicted=proj(np.array([points[k]]))[0]
            ax.plot(*observed,"yx",ms=5); ax.plot(*np.array([observed,predicted]).T,"y:",lw=.8)
        ax.set(xlim=(0,rgb.shape[1]),ylim=(rgb.shape[0],0),title=title)
        ax.axis("off")
    fig.legend([plt.Line2D([],[],color=v,lw=2) for v in COLORS.values()]+[plt.Line2D([],[],color="y",marker="x",ls="")],
               [*COLORS,"withheld image point"],ncol=7,loc="lower center",bbox_to_anchor=(.5,.01),frameon=False)
    fig.suptitle("Photo registration  |  projected 3D contours",fontsize=16,fontweight="bold")
    fig.savefig(out/"photo_overlays.png",dpi=155); plt.close(fig)
    return stats

def preview(out,gap):
    from skimage.measure import marching_cubes
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    from geometry import Grid
    fig=plt.figure(figsize=(12,5.2))
    fig.subplots_adjust(left=0,right=1,top=.90,bottom=.11,wspace=.01)
    first=fig.add_subplot(121,projection="3d"); second=fig.add_subplot(122,projection="3d")
    g=Grid.make(6,gap)
    surface=np.pad(g.tags>0,1)
    v,faces,_,_=marching_cubes(surface.astype(np.uint8),.5,spacing=(g.h,)*3)
    tri=(v+np.array([a[0]-g.h for a in g.axes]))[faces]
    normals=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]);normals/=np.maximum(1e-16,np.linalg.norm(normals,axis=1)[:,None])
    light=np.clip(normals@np.array([-.32,-.42,.84]),-1,1)*.22+.74
    tone=np.tile(np.array([.32,.62,.68]),(len(tri),1));tone[tri[:,:,1].mean(axis=1)<0]=[.84,.60,.30]
    first.add_collection3d(Poly3DCollection(tri,facecolors=np.clip(tone*light[:,None],0,1),edgecolor="none",rasterized=True))
    theta=np.linspace(0,2*np.pi,61)
    s=np.linspace(0,RUN,24)[:,None]; r,z=funnel(s)
    for i,x in enumerate(CENTERS):
        second.plot_surface(x+r*np.cos(theta),np.broadcast_to(gap+s,(len(s),len(theta))),
                            z+r*np.sin(theta),color="#328aa2",alpha=.9,linewidth=0)
        second.text(x,gap+RUN+15,28,str(i+1),fontsize=9,color="#173d49")
    for name,line in lines(gap):
        color={"inlet":"#ae7220","filter":"#1d806e","lip":"#1c789a","outlet":"#8d3b68","rod":"#69821b","shell":"#96a6ae"}[name]
        second.plot(*line.T,color=color,lw=1.4)
    for ax,title in [(first,"Air volume  |  closed cut planes"),(second,"Port geometry  |  outer shell removed")]:
        ax.set(xlim=(INLET_X,565),ylim=(-225,225),zlim=(-108,110),title=title)
        ax.set_box_aspect((670,450,218));ax.view_init(24,-132 if ax is first else -60);ax.set_axis_off()
    fig.suptitle("Turner S54  |  Photo-based flow geometry",fontsize=16,fontweight="bold")
    fig.text(.5,.04,"Amber: upstream inlet     Teal: common plenum / trumpets     Green outline: filter seat     Numbering: 1 to 6 from the inlet end",ha="center",fontsize=10)
    fig.savefig(out/"geometry_preview.png",dpi=155);plt.close(fig)
