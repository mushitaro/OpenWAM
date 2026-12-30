"""Frequency-domain port impedance, independent of the finite FIR recording duration."""
import csv
import time
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import gmres, LinearOperator
from pyamg import smoothed_aggregation_solver
from threadpoolctl import threadpool_limits
from geometry import Grid
from acoustics import RHO, SOUND, RESISTANCE, PORT_NAMES

FREQUENCIES=(45,77.5,90,97.5,110,135,155,170,195,220,232.5,292.5,330,450,550)

def laplacian(edges,n):
    a,b=edges.T
    return sparse.coo_matrix((np.tile([1.,1.,-1.,-1.],(len(a),1)).T.ravel(),
        (np.r_[a,b,a,b],np.r_[a,b,b,a])),shape=(n,n)).tocsc()

def solve(grid,frequencies):
    cells,_,edges,filter_edge,_,ports=grid.network()
    count=len(cells); h=grid.h/1000
    wall=laplacian(edges[~filter_edge],count)
    screen=laplacian(edges[filter_edge],count)
    src=np.zeros((count,7))
    for j,port in enumerate(ports): src[port,j]=1/len(port)
    inlet=src[:,0]*len(ports[0])
    with threadpool_limits(limits=1):
        hierarchy=smoothed_aggregation_solver((wall+screen+.0006*sparse.eye(count)).tocsr(),
                                              max_coarse=80)
    real=hierarchy.aspreconditioner()
    precond=LinearOperator((count,count),dtype=np.complex128,
                           matvec=lambda v:real@v.real+1j*(real@v.imag))
    for f in frequencies:
        start=time.monotonic()
        omega=2*np.pi*f
        kh=omega*h/SOUND
        scale=1j*omega*RHO*h
        matrix=wall+scale/(RESISTANCE+scale)*screen+sparse.diags(-kh**2+1j*kh*inlet,format="csc")
        rhs=1j*omega*RHO/h*src
        with threadpool_limits(limits=1):
            pressure=np.empty_like(rhs)
            for k in range(7):
                pressure[:,k],info=gmres(matrix,rhs[:,k],M=precond,rtol=2e-8,atol=0,
                                         restart=50,maxiter=5)
                if info: raise ValueError(f"GMRES did not converge at {f} Hz, port {k}")
            residual=np.linalg.norm(matrix@pressure-rhs)/np.linalg.norm(rhs)
            z=src.T@pressure
        del pressure
        yield f,z,float(residual),time.monotonic()-start

def export(out,h,frequencies):
    with (out/f"impedance_{h}mm.csv").open("x",newline="") as f:
        w=csv.writer(f)
        w.writerow(["Hz","receiver","source","real_Pa_s_m3","imag_Pa_s_m3","magnitude_Pa_s_m3",
                    "phase_deg","relative_linear_residual","solve_seconds"])
        for hz,z,res,sec in solve(Grid.make(h,45),frequencies):
            if res>1e-7 or not np.isfinite(z).all(): raise ValueError("Frequency solve failed")
            for i in range(7):
                for j in range(7):
                    v=z[i,j]
                    w.writerow([hz,PORT_NAMES[i],PORT_NAMES[j],v.real,v.imag,abs(v),np.angle(v,deg=True),res,sec])
            f.flush()

