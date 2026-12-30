"""Conservative staggered finite-volume linear acoustics on the mouth-cut domain.
Input Q is positive INTO the air domain. Port 0 is a volume source in parallel with
a local plane-wave matched termination. Other ports are prescribed volume velocities.
"""
import csv
import numpy as np
from numba import njit
from app.simulator.turner_plenum_boundary import convolve_flows
from geometry import Grid

RHO, SOUND, DT = 1.20, 343., 9e-6
RESISTANCE = 40.  # Assumed filter specific resistance, Pa / (m/s).
PORT_NAMES = ["inlet"]+[f"mouth{i}" for i in range(1,7)]

@njit(cache=True)
def _advance(edges, drag, force, port_ids, offsets, duct, pressure_factor,
             area, mat, inlet_loss, common):
    count=len(duct)
    p=np.zeros(count)
    face_u=np.zeros(len(edges))
    out=np.zeros((len(mat),7))
    nbox=count-duct.sum()
    for t in range(len(mat)):
        for e in range(len(edges)):
            a,b=edges[e]
            face_u[e]=drag[e]*face_u[e]+force[e]*(p[a]-p[b])
        for e in range(len(edges)):
            a,b=edges[e]
            loss=pressure_factor*area*face_u[e]
            p[a]-=loss
            p[b]+=loss
        for k in range(7):
            i,j=offsets[k],offsets[k+1]
            gain=pressure_factor*mat[t,k]/(j-i)
            for n in range(i,j):
                cell=port_ids[n]
                p[cell]+=gain
                if k==0:
                    p[cell]/=1+inlet_loss
        if common:
            total=0.
            for n in range(count):
                if not duct[n]: total+=p[n]
            for n in range(count):
                if not duct[n]: p[n]=total/nbox
        for k in range(7):
            i,j=offsets[k],offsets[k+1]
            for n in range(i,j):
                out[t,k]+=p[port_ids[n]]/(j-i)
    return out

class AcousticBench:
    def __init__(self,grid,resistance=RESISTANCE):
        _,_,self.edges,filt,self.duct,ports=grid.network()
        self.ports=ports
        self.port_ids=np.concatenate(ports)
        self.offsets=np.r_[0,np.cumsum([len(p) for p in ports])]
        h=grid.h/1000
        if SOUND*DT/h*np.sqrt(3)>=1: raise ValueError("Acoustic CFL limit")
        damping=filt*resistance*DT/(2*RHO*h)
        self.drag=(1-damping)/(1+damping)
        self.force=DT/(RHO*h*(1+damping))
        self.pfactor=RHO*SOUND**2*DT/h**3
        self.area=h*h
        self.inlet_loss=self.pfactor*self.area/(RHO*SOUND)

    def run(self,q,common=False):
        return _advance(self.edges,self.drag,self.force,self.port_ids,self.offsets,self.duct,
                        self.pfactor,self.area,np.asarray(q,dtype=float),self.inlet_loss,common)

def pulse(t,onset,width,peak):
    phase=np.clip((t-onset)/width,0,1)
    return peak*np.sin(np.pi*phase)**2

def straight_tube_check():
    """Compare with the analytic plane wave p=rho*c*Q/A delayed by distance/c."""
    h=.008
    area=h*h
    n=150
    t=(np.arange(500)+1)*DT
    q=np.zeros((len(t),7))
    q[:,1]=pulse(t,0,.0011,1e-6)
    k=RHO*SOUND**2*DT/h**3
    ports=np.array([n-1,0,25,40,55,70,85],dtype=np.int32)
    p=_advance(np.column_stack([np.arange(n-1),np.arange(1,n)]),
               np.ones(n-1),np.full(n-1,DT/(RHO*h)),ports,np.arange(8),
               np.ones(n,dtype=bool),k,area,q,k*area/(RHO*SOUND),False)
    expected=RHO*SOUND/area*pulse(t-25.5*h/SOUND,0,.0011,1e-6)
    err=float(np.linalg.norm(p[:,2]-expected)/np.linalg.norm(expected))
    if err>.02: raise ValueError("Analytic plane-wave propagation check failed")
    return {"relative_waveform_error":err,"model_peak_Pa":float(p[:,2].max()),
            "analytic_peak_Pa":float(expected.max())}

def troughs(t,p):
    result=[]
    early=t<.004
    for wave in p[:,1:].T:
        trough=int(np.argmin(wave[early]))
        onset=np.flatnonzero(wave[:trough+1]<=wave[trough]*.1)
        result.append({"min_Pa":float(wave[trough]),"trough_ms":1000*t[trough],
                       "ten_percent_ms":1000*t[onset[0]]})
    return result

def summarize_error(p,y):
    err=(p[:,1:]-y[:,1:])
    spatial=err-err.mean(axis=1,keepdims=True)
    return {"rms_Pa":float(np.sqrt(np.mean(err**2))),
            "spatial_rms_Pa":float(np.sqrt(np.mean(spatial**2))),
            "per_mouth_rms_Pa":np.sqrt(np.mean(err**2,axis=0)).tolist()}

def run_acoustics(out):
    t=(np.arange(1400)+1)*DT
    excit=np.zeros((len(t),7))
    excit[:,3]=pulse(t,0,.00070,-.001)
    hold=np.zeros_like(excit)
    for k,start,width,ampl in [(1,.00041,.0014,-.00071),(3,.00111,.00095,-.00046),
                                (6,.00149,.00177,-.00082),(4,.00180,.00125,.00032),
                                (2,.0032,.00065,-.00059),(5,.0045,.0011,-.00068)]:
        hold[:,k]=pulse(t,start,width,ampl)
    summary={}
    for gap,h,res in [(25,8,40),(45,8,40),(65,8,40),(45,10,40),(45,6,40),(45,8,0),(45,8,80)]:
        key=f"gap{gap}_h{h}_r{res}"
        model=AcousticBench(Grid.make(h,gap),res)
        wave=model.run(excit)
        summary[key]=troughs(t,wave)
        np.savetxt(out/(key+"_pulse.csv"),np.column_stack([t,excit[:,3],wave]),delimiter=",",
                   header="t_s,Q3_m3s,"+",".join(p+"_Pa" for p in PORT_NAMES),comments="")
        if (gap,h,res)==(45,6,40): reference=model.run(hold)
    model=AcousticBench(Grid.make(8,45))
    # A discrete one-sample Q=1 produces the convolution coefficients, dimension Pa/(m3/s).
    impulse=np.zeros((2800,7))
    kernel=np.empty((len(impulse),7,7))
    for k in range(7):
        impulse[:]=0
        impulse[0,k]=1.
        kernel[:,:,k]=model.run(impulse)
    np.savez_compressed(out/"boundary_kernel.npz",dt_s=DT,kernel=kernel,ports=PORT_NAMES,
                        port_area_m2=np.array([len(i)*model.area for i in model.ports]),
                        rho_kgm3=RHO,sound_ms=SOUND,filter_resistance_Pa_s_m=RESISTANCE)
    prediction=convolve_flows(kernel,hold)
    same=model.run(hold)
    common=model.run(hold,common=True)
    # Band-limited descriptive transfer of the published finite kernel; quantify truncation per pair.
    with (out/"frequency_response.csv").open("w",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["Hz","receiver","source","real_Pa_s_m3","imag_Pa_s_m3","magnitude_Pa_s_m3",
                         "phase_deg","relative_change_last_25pct_window"])
        for hz in (45,77.5,90,97.5,110,135,155,170,195,220,232.5,292.5,330,450,550):
            basis=np.exp(-2j*np.pi*hz*np.arange(len(kernel))*DT)
            z=np.einsum("t,tij->ij",basis,kernel)
            n=len(kernel)*3//4
            zshort=np.einsum("t,tij->ij",basis[:n],kernel[:n])
            for i in range(7):
                for j in range(7):
                    w=z[i,j]
                    writer.writerow([hz,PORT_NAMES[i],PORT_NAMES[j],w.real,w.imag,abs(w),
                                     np.angle(w,deg=True),abs(w-zshort[i,j])/max(abs(w),1e-12)])
    np.savetxt(out/"holdout.csv",np.column_stack([t,hold,reference,prediction,common]),delimiter=",",
               header="t_s,"+",".join(prefix+p for prefix in ("Q_","reference_","kernel_","uniform_")
                                      for p in PORT_NAMES),comments="")
    return {"pulse":summary,"holdout":{"timespan_ms":1000*t[-1],"kernel_vs_fine":summarize_error(prediction,reference),
            "uniform_vs_fine":summarize_error(common,reference),"algebraic_replay_max_Pa":float(np.max(abs(prediction-same))),
            "kernel_duration_ms":len(kernel)*DT*1000,"dt_s":DT}}

