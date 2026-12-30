// light_ve.cpp - conservative quasi-1D gas-exchange kernel for the thin S54 map deck.
//
// Purpose: charging efficiency (trapped FRESH air at intake valve closing) for one
// operating point (rpm, relative opening area, intake/exhaust cam spread).
//
// Design rule: every boundary hands the SAME mass / energy / burned-gas flow to both
// of its sides, so conservation holds to round-off by construction. The run audits it.
//
//   pipes      finite volume, MUSCL + HLLC, SSP-RK2, tapered area, two gases (air / burned)
//   throttle   one compressible orifice between two pipes (constant-pressure jet)
//   area step  the same orifice with the smaller pipe as its throat (a jump inside a pipe is mesh dependent)
//   valves     compressible orifice between a pipe end and the cylinder
//   junctions  zero volume, enthalpy and composition mixed; equal pressure, or (merge=1) the collector and
//              crosspipe section take the momentum balance of the merging streams
//   airbox     optional: one volume, a pipe along the cylinder row that trumpets and duct open into sideways,
//              or the 3D shape of the box as a grid of cells with linear acoustics (airbox=3, box_grid=<file>)
//   flap       optional: the CSL's inlet flap. A main inlet path that the flap shuts at the box, and a narrow pipe that stays open
//   rail       optional: pressure-equalising rail along the cylinder row, one branch pipe from each runner just after its
//              throttle, and a return hose from the middle of the rail through the idle valve (ICV) to the airbox side
//   cylinder   0D, Wiebe heat release, Woschni wall heat
//
// Build: g++ -O2 -std=c++17 -o light_ve light_ve.cpp
// Run  : ./light_ve [deck=<file>] [trace=<file>] rpm=2400 ro=1.001 in=130 ex=128
//        trace=<file>: after the result, one more cycle is run and one cylinder is written against its crank angle
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

static const double PI = 3.14159265358979323846;
static inline double sqr(double x) { return x * x; }

// ---------------------------------------------------------------- gas (two species, constant cv)
static const double R_A = 287.05, CV_A = R_A / 0.40;   // fresh air, gamma 1.40
static const double G_A = 1.40;
static const double R_B = 291.0, CV_B = R_B / 0.30;    // burned gas, gamma 1.30
struct Mix {
  double R, cv, cp, g;
  explicit Mix(double Y) {
    R = R_A + (R_B - R_A) * Y;
    cv = CV_A + (CV_B - CV_A) * Y;
    cp = cv + R;
    g = cp / cv;
  }
};
// mass flux per unit area from stagnation (p0, T0) to back pressure pb, choked below the critical ratio
static double psi(double p0, double T0, double pb, double g, double R) {
  if (pb >= p0) return 0.0;
  double pr = pb / p0, prc = std::pow(2.0 / (g + 1.0), g / (g - 1.0));
  if (pr < prc) pr = prc;
  return p0 / std::sqrt(R * T0) * std::sqrt(2.0 * g / (g - 1.0) * (std::pow(pr, 2.0 / g) - std::pow(pr, (g + 1.0) / g)));
}
// bracketed root (Illinois). f(a) and f(b) must have opposite signs (or one of them is ~0).
template <class F> static double root(F f, double a, double b) {
  double fa = f(a), fb = f(b);
  if (fa == 0.0) return a;
  if (fb == 0.0) return b;
  if (fa * fb > 0.0) return std::fabs(fa) < std::fabs(fb) ? a : b;
  int side = 0;
  for (int it = 0; it < 60; ++it) {
    double c = (a * fb - b * fa) / (fb - fa), fc = f(c);
    if (fc == 0.0 || std::fabs(b - a) < 1e-11 * (std::fabs(a) + std::fabs(b))) return c;
    if (fc * fb > 0.0) { b = c; fb = fc; if (side == -1) fa *= 0.5; side = -1; }
    else               { a = c; fa = fc; if (side == +1) fb *= 0.5; side = +1; }
  }
  return 0.5 * (a + b);
}

// ---------------------------------------------------------------- 0D volume (cylinder, catalyst can, ambient)
struct Vol {
  std::string name;
  bool fixed = false;               // ambient reservoir
  double ma = 0, mb = 0, U = 0, V = 0;
  double p = 0, T = 0, Y = 0;       // cached state
  double dma = 0, dmb = 0, dU = 0;  // rates of the current stage
  double ma0 = 0, mb0 = 0, U0 = 0;
  void set(double p_, double T_, double Y_, double V_) {
    V = V_; Mix g(Y_);
    double m = p_ * V / (g.R * T_);
    ma = m * (1 - Y_); mb = m * Y_; U = m * g.cv * T_;
    p = p_; T = T_; Y = Y_;
  }
  void update() {
    if (fixed) return;
    double m = ma + mb;
    Y = std::min(1.0, std::max(0.0, mb / m));
    double cv = ma * CV_A + mb * CV_B, R = ma * R_A + mb * R_B;
    T = U / cv; p = R * T / V;
    if (!(m > 0) || !(T > 0)) throw std::runtime_error("non-physical state in volume " + name);
  }
  // receive mass flow md (kg/s, may be negative) carrying total enthalpy h0 and burned fraction Yc
  void add(double md, double h0, double Yc) { dma += md * (1 - Yc); dmb += md * Yc; dU += md * h0; }
};

// ---------------------------------------------------------------- pipe
struct Pipe {
  std::string name;
  int n = 0; double dx = 0;
  std::vector<double> Af, Vc, Dc, Tw;                 // face areas, cell volumes, cell diameters, wall temps
  std::vector<double> Q, Q0, dQ;                      // extensive conserved [mass, momentum, energy, burned mass]
  std::vector<double> rho, u, p, Y, T, c;             // primitives
  double FL[4] = {0, 0, 0, 0}, FR[4] = {0, 0, 0, 0};  // end fluxes in +x direction
  double heat = 0;                                    // wall heat rate of the current stage (W, into gas)
  std::vector<double> Ks, Hs, Ts;                     // catalyst substrate cells: laminar resistance and heat exchange [1/m2], substrate temperature [K] (empty: none)
  // prof: (x [m], diameter [m]) breakpoints, tw: (x_end [m], wall temperature [K]) segments
  void build(const std::string& nm, const std::vector<std::pair<double, double>>& prof,
             const std::vector<std::pair<double, double>>& tw, double dx_target) {
    name = nm;
    double L = prof.back().first;
    n = std::max(2, (int)std::lround(L / dx_target));
    dx = L / n;
    auto dia = [&](double x) {
      for (size_t k = 1; k < prof.size(); ++k)
        if (x <= prof[k].first + 1e-12) {
          double s = prof[k].first - prof[k - 1].first;
          double f = s > 0 ? (x - prof[k - 1].first) / s : 1.0;
          return prof[k - 1].second + f * (prof[k].second - prof[k - 1].second);
        }
      return prof.back().second;
    };
    Af.resize(n + 1); Vc.resize(n); Dc.resize(n); Tw.resize(n);
    for (int i = 0; i <= n; ++i) Af[i] = PI / 4 * sqr(dia(i * dx));
    for (int i = 0; i < n; ++i) {
      const int sub = 8; double v = 0;                // cell volume by sub-sampling the profile
      for (int s = 0; s < sub; ++s) v += PI / 4 * sqr(dia((i + (s + 0.5) / sub) * dx)) * dx / sub;
      Vc[i] = v; Dc[i] = std::sqrt(4 * v / dx / PI);
      double xc = (i + 0.5) * dx; Tw[i] = tw.back().second;
      for (auto& s : tw) if (xc <= s.first) { Tw[i] = s.second; break; }
    }
    Q.assign(4 * n, 0); Q0 = Q; dQ = Q;
    rho.resize(n); u.resize(n); p.resize(n); Y.resize(n); T.resize(n); c.resize(n);
  }
  void fill(double p_, double T_, double Y_) {
    Mix g(Y_);
    for (int i = 0; i < n; ++i) {
      double m = p_ / (g.R * T_) * Vc[i];
      Q[4 * i] = m; Q[4 * i + 1] = 0; Q[4 * i + 2] = m * g.cv * T_; Q[4 * i + 3] = m * Y_;
    }
  }
  void prim() {
    for (int i = 0; i < n; ++i) {
      double m = Q[4 * i];
      if (!(m > 0)) throw std::runtime_error("negative mass in pipe " + name);
      rho[i] = m / Vc[i]; u[i] = Q[4 * i + 1] / m;
      Y[i] = std::min(1.0, std::max(0.0, Q[4 * i + 3] / m));
      Mix g(Y[i]);
      double e = Q[4 * i + 2] / m - 0.5 * sqr(u[i]);
      if (!(e > 0)) throw std::runtime_error("negative internal energy in pipe " + name);
      T[i] = e / g.cv; p[i] = rho[i] * g.R * T[i]; c[i] = std::sqrt(g.g * g.R * T[i]);
    }
  }
  double mass() const { double s = 0; for (int i = 0; i < n; ++i) s += Q[4 * i]; return s; }
  double energy() const { double s = 0; for (int i = 0; i < n; ++i) s += Q[4 * i + 2]; return s; }
};

static inline double minmod(double a, double b) { return a * b <= 0 ? 0.0 : (std::fabs(a) < std::fabs(b) ? a : b); }
static void hllc(const double* L, const double* Rr, double* F) {   // states: rho, u, p, Y
  Mix gl(L[3]), gr(Rr[3]);
  double rl = L[0], ul = L[1], pl = L[2], rr = Rr[0], ur = Rr[1], pr = Rr[2];
  double cl = std::sqrt(gl.g * pl / rl), cr = std::sqrt(gr.g * pr / rr);
  double El = pl / (gl.g - 1) + 0.5 * rl * ul * ul, Er = pr / (gr.g - 1) + 0.5 * rr * ur * ur;
  double SL = std::min(ul - cl, ur - cr), SR = std::max(ul + cl, ur + cr);
  double SM = (pr - pl + rl * ul * (SL - ul) - rr * ur * (SR - ur)) / (rl * (SL - ul) - rr * (SR - ur));
  auto phys = [](double r, double u, double p, double E, double Y, double* f) {
    f[0] = r * u; f[1] = r * u * u + p; f[2] = u * (E + p); f[3] = r * u * Y;
  };
  if (SL >= 0) { phys(rl, ul, pl, El, L[3], F); return; }
  if (SR <= 0) { phys(rr, ur, pr, Er, Rr[3], F); return; }
  if (SM >= 0) {
    double f[4]; phys(rl, ul, pl, El, L[3], f);
    double k = rl * (SL - ul) / (SL - SM);
    double Us[4] = {k, k * SM, k * (El / rl + (SM - ul) * (SM + pl / (rl * (SL - ul)))), k * L[3]};
    double Uo[4] = {rl, rl * ul, El, rl * L[3]};
    for (int q = 0; q < 4; ++q) F[q] = f[q] + SL * (Us[q] - Uo[q]);
  } else {
    double f[4]; phys(rr, ur, pr, Er, Rr[3], f);
    double k = rr * (SR - ur) / (SR - SM);
    double Us[4] = {k, k * SM, k * (Er / rr + (SM - ur) * (SM + pr / (rr * (SR - ur)))), k * Rr[3]};
    double Uo[4] = {rr, rr * ur, Er, rr * Rr[3]};
    for (int q = 0; q < 4; ++q) F[q] = f[q] + SR * (Us[q] - Uo[q]);
  }
}

// ---------------------------------------------------------------- pipe end seen from a boundary
struct End {
  Pipe* P; int side;                 // 0 = left end, 1 = right end
  double rho, w, p, Y, c, A; Mix g;  // w = velocity along the outward normal
  End(Pipe* P_, int s) : P(P_), side(s), g(0) {
    int i = s ? P->n - 1 : 0;
    rho = P->rho[i]; p = P->p[i]; Y = P->Y[i]; c = P->c[i];
    w = s ? P->u[i] : -P->u[i]; A = s ? P->Af[P->n] : P->Af[0]; g = Mix(Y);
  }
  // outgoing simple wave of the pipe gas: outward velocity at boundary pressure pb
  double wchar(double pb) const { return w + 2 * c / (g.g - 1) * (1 - std::pow(pb / p, (g.g - 1) / (2 * g.g))); }
  double pwall() const { return p * std::pow(std::max(1e-3, 1 + (g.g - 1) * w / (2 * c)), 2 * g.g / (g.g - 1)); }
  double psonic() const {
    double cs = std::max(1e-3 * c, (g.g - 1) / (g.g + 1) * (w + 2 * c / (g.g - 1)));
    return p * std::pow(cs / c, 2 * g.g / (g.g - 1));
  }
  double rhoIsen(double pb) const { return rho * std::pow(pb / p, 1 / g.g); }
  // write the end flux: md = mass flow leaving the pipe (negative = entering), wabs = |boundary velocity|
  void flux(double md, double wabs, double pb, double h0, double Yc) const {
    double s = side ? 1.0 : -1.0;
    double* F = side ? P->FR : P->FL;
    F[0] = s * md; F[1] = std::fabs(md) * wabs + pb * A; F[2] = s * md * h0; F[3] = s * md * Yc;
  }
};
// gas at pressure pb entering a pipe of area A with mass flow md and total enthalpy h0: returns |velocity|
static double inflowSpeed(double md, double pb, double A, double h0, const Mix& g) {
  double k = md * g.R / (pb * A), a = 0.5 * k * k;
  double Tb = a > 1e-300 ? 2 * h0 / (g.cp + std::sqrt(g.cp * g.cp + 4 * a * h0)) : h0 / g.cp;
  return k * Tb;
}

// pipe end <-> volume through an orifice of effective area At (At = pipe area: open end, At = 0: wall)
static void endVol(Pipe* P, int side, Vol& v, double At) {
  End e(P, side);
  double pw = e.pwall();
  if (At < 1e-9) { e.flux(0, 0, pw, 0, 0); return; }
  At = std::min(At, e.A);
  if (pw > v.p) {                                   // pipe -> volume
    double md = 0, wb = 0, h0 = 0;
    auto f = [&](double pb) {
      wb = e.wchar(pb);
      double r = e.rhoIsen(pb), Tb = pb / (r * e.g.R);
      h0 = e.g.cp * Tb + 0.5 * wb * wb;
      double T0 = h0 / e.g.cp, p0 = pb * std::pow(T0 / Tb, e.g.g / (e.g.g - 1));
      md = r * wb * e.A;
      return md - At * psi(p0, T0, v.p, e.g.g, e.g.R);
    };
    double pb = root(f, std::min(e.psonic(), pw), pw);
    f(pb);
    if (md < 0) { md = 0; wb = 0; }
    e.flux(md, wb, pb, h0, e.Y);
    v.add(md, h0, e.Y);
  } else {                                          // volume -> pipe
    Mix gv(v.Y);
    double h0 = gv.cp * v.T, md = 0, wb = 0;
    auto f = [&](double pb) {
      md = At * psi(v.p, v.T, pb, gv.g, gv.R);
      wb = inflowSpeed(md, pb, e.A, h0, gv);
      return e.wchar(pb) + wb;
    };
    double pb = root(f, pw, v.p);
    f(pb);
    e.flux(-md, wb, pb, h0, v.Y);
    v.add(-md, h0, v.Y);
  }
}

// pipe a (right end) -> orifice At -> pipe b (left end), either direction
static void orifice(Pipe* a, Pipe* b, double At) {
  End ea(a, 1), eb(b, 0);
  bool fwd = ea.pwall() >= eb.pwall();
  End& up = fwd ? ea : eb;
  End& dn = fwd ? eb : ea;
  double pwu = up.pwall(), pwd = dn.pwall();
  At = std::min(At, std::min(up.A, dn.A));
  if (At < 1e-9 || pwu <= pwd) { up.flux(0, 0, pwu, 0, 0); dn.flux(0, 0, pwd, 0, 0); return; }
  double md = 0, wu = 0, wd = 0, h0 = 0, pd = pwd;
  auto f = [&](double pu) {
    wu = up.wchar(pu);
    double r = up.rhoIsen(pu), Tu = pu / (r * up.g.R);
    h0 = up.g.cp * Tu + 0.5 * wu * wu;
    double T0 = h0 / up.g.cp, p0 = pu * std::pow(T0 / Tu, up.g.g / (up.g.g - 1));
    md = std::max(0.0, r * wu * up.A);
    auto fd = [&](double q) { wd = inflowSpeed(md, q, dn.A, h0, up.g); return dn.wchar(q) + wd; };
    double hi = pwd * 1.5;
    while (fd(hi) > 0 && hi < 1e3 * pwd) hi *= 2;
    pd = root(fd, pwd, hi);
    fd(pd);
    return md - At * psi(p0, T0, pd, up.g.g, up.g.R);
  };
  double pu = root(f, std::min(up.psonic(), pwu), pwu);
  f(pu);
  up.flux(md, wu, pu, h0, up.Y);
  dn.flux(-md, wd, pd, h0, up.Y);
}

// zero-volume constant-pressure junction of N pipe ends
// Junction of pipe ends without volume. Mass and energy are handed over exactly.
// common < 0: every pipe sees the same pressure.
// common >= 0: that pipe continues the others along one axis (collector, crosspipe section). Streams of unequal speed mix in it at
//              constant area, so its pressure is higher than the pressure p at the mouths of the others by the momentum balance
//              dp = rho (sum w^2 A - (sum w A)^2 / A_common) / A_common  (w, A: the other pipes).  A fast stream leaving one pipe
//              therefore lowers the pressure the other pipes see. dp is second order in the flow: small waves see equal pressure.
struct Junction { std::vector<std::pair<Pipe*, int>> ends; int common = -1; };
static void junction(const Junction& J) {
  const int N = (int)J.ends.size(), c = J.common;
  std::vector<End> e; e.reserve(N);
  for (auto& x : J.ends) e.emplace_back(x.first, x.second);
  std::vector<double> md(N), wb(N), h0(N), pbk(N);
  double Ymix = 0, hmix = 0, min_in = 0;
  auto f = [&](double pj) {
    double dp = 0;
    if (c >= 0) {
      double S = 0, W2 = 0, Q = 0;
      for (int k = 0; k < N; ++k) if (k != c) {
        double w = e[k].wchar(pj), r = e[k].rho;
        if (w > 0) { double pb = std::max(pj, e[k].psonic()); if (pb > pj) w = e[k].wchar(pb); r = e[k].rhoIsen(pb); }
        S += r * w * w * e[k].A; W2 += w * w * e[k].A; Q += w * e[k].A;
      }
      if (W2 > 0) dp = S / W2 * (W2 - Q * Q / e[c].A) / e[c].A;
    }
    double sum_in = 0, sY = 0, sH = 0;
    for (int k = 0; k < N; ++k) {                   // pipes discharging into the junction
      double pb = k == c ? pj + dp : pj, w = e[k].wchar(pb);
      md[k] = 0; wb[k] = 0; pbk[k] = pb;
      if (w <= 0) continue;
      double ps = e[k].psonic();
      if (pb < ps) { pb = ps; w = e[k].wchar(pb); }  // choked discharge
      double r = e[k].rhoIsen(pb), Tb = pb / (r * e[k].g.R);
      md[k] = r * w * e[k].A; wb[k] = w; pbk[k] = pb; h0[k] = e[k].g.cp * Tb + 0.5 * w * w;
      sum_in += md[k]; sY += md[k] * e[k].Y; sH += md[k] * h0[k];
    }
    min_in = sum_in;
    double sum = sum_in;
    if (sum_in > 0) { Ymix = sY / sum_in; hmix = sH / sum_in; }
    for (int k = 0; k < N; ++k) {                   // pipes fed by the junction
      double pb = k == c ? pj + dp : pj, w = e[k].wchar(pb);
      if (w > 0) continue;
      Mix g = sum_in > 0 ? Mix(Ymix) : e[k].g;
      double h = sum_in > 0 ? hmix : e[k].g.cp * e[k].p / (e[k].rho * e[k].g.R);
      double Tb = std::max(0.2 * h / g.cp, (h - 0.5 * w * w) / g.cp);
      md[k] = pb / (g.R * Tb) * w * e[k].A; wb[k] = -w; h0[k] = h;
      sum += md[k];
    }
    return sum;
  };
  double lo = 1e300, hi = 0;
  for (auto& x : e) { double pw = x.pwall(); lo = std::min(lo, pw); hi = std::max(hi, pw); }
  if (c >= 0) for (int it = 0; it < 40 && f(lo) < 0; ++it) lo *= 0.9;   // the common pipe can draw the others below their rest pressure
  double pj = hi > lo * (1 + 1e-13) ? root(f, lo, hi) : lo;
  f(pj);
  double out = 0;
  for (int k = 0; k < N; ++k) if (md[k] < 0) out -= md[k];
  double scale = (min_in > 0 && out > 0) ? min_in / out : 0.0;   // exact mass balance
  if (!(min_in > 0 && out > 0)) for (int k = 0; k < N; ++k) md[k] = 0;
  for (int k = 0; k < N; ++k) {
    if (md[k] > 0) e[k].flux(md[k], wb[k], pbk[k], h0[k], e[k].Y);
    else if (md[k] < 0) e[k].flux(md[k] * scale, wb[k], pbk[k], hmix, Ymix);
    else e[k].flux(0, 0, e[k].pwall(), 0, 0);
  }
}

// volume <-> volume orifice
static void volOrifice(Vol& a, Vol& b, double At) {
  Vol& up = a.p >= b.p ? a : b;
  Vol& dn = a.p >= b.p ? b : a;
  Mix g(up.Y);
  double md = At * psi(up.p, up.T, dn.p, g.g, g.R), h0 = g.cp * up.T;
  up.add(-md, h0, up.Y);
  dn.add(md, h0, up.Y);
}

// ---------------------------------------------------------------- parameters
struct Par {
  std::map<std::string, double> v;
  std::map<std::string, std::string> s;   // text parameters
  double operator()(const std::string& k) const {
    auto it = v.find(k);
    if (it == v.end()) throw std::runtime_error("unknown parameter " + k);
    return it->second;
  }
};
static Par defaults() {
  Par P;
  auto& v = P.v;
  // operating point
  v["rpm"] = 2400; v["ro"] = 100; v["in"] = 100; v["ex"] = 100;      // ro: relative opening area [%]; spreads [deg]
  v["p_amb"] = 94480; v["T_amb"] = 298.15; v["lambda"] = 1.0;
  // numerics
  v["cfl"] = 0.8; v["dx_in"] = 0.010; v["dx_ex"] = 0.020; v["cycles"] = 40; v["min_cycles"] = 4; v["tol"] = 1e-3;
  v["trace_cyl"] = 1;   // cylinder written by trace=<file>
  // throttle: A_eff = cd * ro/100 * ro_factor * a_ecu / 6, cd from cd_thr (small opening) to cd_wot (ro 100)
  v["a_ecu_mm2"] = 11918; v["cd_thr"] = 0.69; v["cd_wot"] = 0.90; v["ro_factor"] = 1.0; v["a_thr_mm2"] = -1;
  v["m_ref_g"] = 0.60606;                                            // ECU reference air mass per cylinder
  // engine (v14 owner preset)
  v["bore"] = 87; v["stroke"] = 91; v["rod"] = 139; v["cr"] = 11.5;
  v["in_lift"] = 11.3; v["in_dur"] = 260; v["in_dia"] = 35; v["in_off"] = -2; v["lift_exp"] = 1.6;
  v["curtain_cd"] = 0;   // > 0: a valve's effective area is at most curtain_cd x pi x diameter x lift (0 = no limit)
  v["throat"] = 1;       // port diameter at the valves / valve head diameter (1 = head area; about 0.85 for the seat throat less the stem)
  P.s["vlv_in"] = ""; P.s["vlv_ex"] = "";   // valve files [angle lift_mm Cd]: Cd by lift as the project's solver deck tabulates it (empty = the generator's curve)
  v["ex_lift"] = 11.3; v["ex_dur"] = 260; v["ex_dia"] = 30.5; v["ex_off"] = 1;
  v["wiebe_start"] = -15; v["wiebe_dur"] = 60; v["wiebe_a"] = 6.9; v["wiebe_m"] = 2.0;
  v["lhv"] = 44e6; v["afr"] = 14.7; v["T_cylwall"] = 450;
  // intake [mm]
  // upstream of the trumpets. airbox 0: constant pressure at the trumpet mouths.  1: inlet duct -> airbox as one volume.
  //                           2: inlet duct -> airbox resolved along the cylinder row (trumpets and duct open into it sideways).
  v["airbox"] = 0; v["duct_len"] = 400; v["duct_d"] = 190; v["duct_exit_w"] = 550; v["duct_exit_h"] = 190; v["duct_end"] = 0;
  v["box_vol_l"] = 22.9; v["box_len"] = 550; v["cyl_pitch"] = 91;
  //                           3: the box as a 3D grid of cells (box_grid=<file written by airbox_grid.py>): small pressure waves in still air
  //                              (linear acoustics), from the round inlet through the filter to the cells in front of each trumpet lip.
  //                              The inside of the trumpets is not in the grid: it is the 1D trumpet pipe. The duct is then only what is
  //                              outside the round inlet (straight, duct_d x duct_len). box_sigma: flow resistance of the filter sheet
  //                              [Pa s/m] = pressure drop / face velocity.
  P.s["box_grid"] = ""; v["box_sigma"] = 0; v["box_cfl"] = 0.5;
  P.s["box_check"] = "";   // <file>: no engine. Repeats the November test on the grid (cylinder 3 draws one pulse, 1 L/s at most, 0.70 ms) and writes the port pressures
  // inlet flap (airbox 1 or 3). 0: none.  1: closed, 2: open. With a flap there are two inlet paths to the box: the duct, shut at the
  // box by the closed flap, and a narrow pipe (byp_d x byp_len, from the open air) that is always open. No default dimensions: give them.
  v["flap"] = 0; v["byp_d"] = 0; v["byp_len"] = 0;
  // shape of what is outside the round inlet (airbox 3). duct_d0 > 0: the duct's open-air end has this diameter (straight for
  // duct_end) and narrows to duct_d over duct_flare (0: over the whole duct_len), for a bell-mouthed inlet.
  // nose_len > 0: a second path from the open air to the round inlet, beside the duct (the CSL part whose ring is divided by a plate:
  // one half open to the engine bay = the duct, the other half narrowing into a long nose = this pipe). Diameters are those of a round
  // pipe of the same area: nose_d0 at the nose's mouth, nose_d1 where it meets the round inlet; nose_tube_d x nose_tube_len is a
  // straight tube ahead of the mouth (0: none). The closed flap shuts the duct and the nose. No default dimensions: give them.
  v["duct_d0"] = 0; v["duct_flare"] = 0; v["nose_len"] = 0; v["nose_d0"] = 0; v["nose_d1"] = 0; v["nose_tube_d"] = 0; v["nose_tube_len"] = 0;
  // nose_notch_d > 0: a hole in the nose's wall at its mouth, open to the air (a round hole of this diameter; nose_notch_len is the
  // length of air that moves with the flow through it). 0: none.
  v["nose_notch_d"] = 0; v["nose_notch_len"] = 0;
  v["trumpet_len"] = 170; v["trumpet_d0"] = 70; v["bore_itb"] = 52; v["runner_len"] = 70; v["port_in_len"] = 105;
  // equalising rail and idle valve [mm]. rail 0: none (each runner is fed by its own throttle only).
  //   1: rail along the row; a branch pipe from each runner, tap_x after the throttle; return hose from the middle of the rail to the idle valve.
  // icv_mm2: the idle valve's share of the DME's opening area (AQ_ABS_LLS). The throttles get the rest of ro, so the total area is the same.
  v["rail"] = 0; v["rail_d"] = 21; v["rail_len"] = 570; v["tap_d"] = 10; v["tap_len"] = 50; v["tap_x"] = 10;
  v["ret_d"] = 21; v["ret_len"] = 550; v["icv_mm2"] = 0;
  // exhaust [mm]
  v["port_ex_len"] = 90; v["prim_len"] = 300; v["prim_d"] = 37.6; v["col_d"] = 65; v["col_len"] = 90;
  v["xpipe"] = 1; v["xsec_len"] = 30;   // crosspipe: 1 = one 4-way node, 2 = measured 30 mm common section, 0 = independent banks
  v["merge"] = 0;                       // 1: collectors and crosspipe section conserve the axial momentum of the merging streams (uses the common section)
                                        // 2: collectors only, 3: crosspipe only (to separate the two effects)
  v["sec_d"] = 52.6; v["sec_len"] = 750; v["mid_len"] = 440;
  v["sec_len_r"] = -1;   // front pipe length of bank 2 (cylinders 4-6) [mm]; negative: same as sec_len (unequal lengths before the catalysts)
  v["ex_delay"] = 0;   // correction, not a dimension: extra front pipe length [mm] that makes the exhaust waves arrive later
  // downstream of the crosspipe. exhaust 1: catalyst, H-pipe, resonator, muffler chambers and pass pipes, tailpipes, as in the preset.
  //                             exhaust 0: cut at the catalyst can (volume + restriction).
  v["exhaust"] = 1; v["cat_vol_l"] = 1.576; v["tail_mm2"] = 1130;
  // catalyst substrate: cat_cpsi > 0 fills the can with square channels (cells per square inch, wall thickness cat_wall [mm]): laminar friction and
  // heat exchange with a substrate that follows the mean gas temperature (time constant cat_tau [s]). 0 = empty can (the earlier results).
  v["cat_cpsi"] = 0; v["cat_wall"] = 0.05; v["cat_tau"] = 0.2;
  v["cat_taper"] = 120; v["cat_d"] = 105.6; v["cat_len"] = 180; v["post_cat_len"] = 270; v["sec2_d"] = 49.6; v["h_offset"] = 80;
  v["h_cross_d"] = -1;   // bore of the H balance tube [mm]; negative: the section 2 bore
  v["h_pipe"] = 1; v["h_cross_len"] = 150; v["h_len"] = 200; v["res_offset"] = 800; v["res_len"] = 300; v["res_d"] = 90; v["rear_tail_len"] = 970;
  v["res_join"] = 0;     // box in section 2: 0 = each pipe has its own chamber, 1 = the two chambers are open to each other half-way along
  v["muf_vol_l"] = 46; v["muf_split"] = 0.6; v["pass1_len"] = 1130; v["pass2_len"] = 1930; v["pass_d"] = 65; v["tail_len"] = 150; v["tail_d"] = 68;
  // wall temperatures [K]
  v["Tw_in"] = 313; v["Tw_inport"] = 400; v["Tw_export"] = 873; v["Tw_prim"] = 1073; v["Tw_col"] = 973; v["Tw_sec"] = 653;
  v["Tw_cat"] = 873; v["Tw_rear"] = 633;
  return P;
}

// ---------------------------------------------------------------- engine
struct Cyl {
  Vol v; double phase = 0;        // crank offset [deg]: local angle = theta - phase, 0 = firing TDC
  double xb = 0, m_air_ivc = 0, m_fuel = 0, q_tot = 0, p_ivc = 1e5, V_ivc = 1e-3, T_ivc = 300;
  bool in_open = false, ex_open = false; double work = 0, heat = 0;
  double rec_air = 0, rec_tot = 0, rec_p = 0, rec_T = 0; int n_ivc = 0;   // last closing
};
// Cd by lift from a valve file, tabulated as the project generator does for the solver deck: 20 even steps up to the file's largest lift
struct CdTable {
  std::vector<double> cd; double step = 0;
  explicit CdTable(const std::string& path = "") {
    if (path.empty()) return;
    std::ifstream f(path);
    if (!f) throw std::runtime_error("cannot open valve file " + path);
    std::vector<std::pair<double, double>> t; int n = 0; double a, l, c;
    f >> n;
    while (n-- > 0 && f >> a >> l >> c) if (l > 0.001) t.push_back({l, c});
    if (t.empty()) throw std::runtime_error("no lift data in valve file " + path);
    std::sort(t.begin(), t.end());
    step = t.back().first / 19;
    for (int i = 0; i < 20; ++i) {
      double x = i * step; size_t j = 1;
      if (x <= t[0].first) { cd.push_back(t[0].second * x / t[0].first); continue; }
      while (j + 1 < t.size() && t[j].first < x) ++j;
      double w = t[j].first > t[j - 1].first ? (x - t[j - 1].first) / (t[j].first - t[j - 1].first) : 1;
      cd.push_back(t[j - 1].second + std::min(1.0, w) * (t[j].second - t[j - 1].second));
    }
  }
  double operator()(double lift_mm) const {
    double x = lift_mm / step; int i = (int)x;
    return i >= 19 ? cd[19] : cd[i] + (x - i) * (cd[i + 1] - cd[i]);
  }
};
struct Engine {
  Par P; CdTable cdt[2]; double B, S, Lr, Vd, Vcl, omega, rpm;
  double dur[2], mop[2], lmax[2], dia[2], lexp, ccap, w0, wd, wa, wm;   // [0] exhaust, [1] intake
  explicit Engine(const Par& p) : P(p) {
    B = P("bore") * 1e-3; S = P("stroke") * 1e-3; Lr = P("rod") * 1e-3; rpm = P("rpm");
    Vd = PI / 4 * B * B * S; Vcl = Vd / (P("cr") - 1); omega = rpm * PI / 30;
    // BMW spread convention (360 = overlap TDC) with the DME reference offsets, as in the project deck:
    //   open_intake = 360 + spread - dur/2 - offset,  open_exhaust = 360 - spread - dur/2 - offset
    dur[1] = P("in_dur"); mop[1] = 360 + P("in") - P("in_off"); lmax[1] = P("in_lift"); dia[1] = P("in_dia");
    dur[0] = P("ex_dur"); mop[0] = 360 - P("ex") - P("ex_off"); lmax[0] = P("ex_lift"); dia[0] = P("ex_dia");
    cdt[0] = CdTable(P.s.at("vlv_ex")); cdt[1] = CdTable(P.s.at("vlv_in"));
    lexp = P("lift_exp"); ccap = P("curtain_cd"); w0 = P("wiebe_start"); wd = P("wiebe_dur"); wa = P("wiebe_a"); wm = P("wiebe_m");
  }
  static double wrap(double a) { a = std::fmod(a, 720.0); return a < 0 ? a + 720 : a; }
  double x(double th) const { double t = th * PI / 180, r = S / 2; return r * (1 - std::cos(t)) + Lr - std::sqrt(Lr * Lr - sqr(r * std::sin(t))); }
  double vol(double th) const { return Vcl + PI / 4 * B * B * x(th); }
  double dvol(double th) const {   // dV/dt
    double t = th * PI / 180, r = S / 2, s = std::sin(t), c = std::cos(t);
    return PI / 4 * B * B * (r * s + r * r * s * c / std::sqrt(Lr * Lr - sqr(r * s))) * omega;
  }
  double lift(double th, bool intake) const {   // [mm] at local crank angle
    double d = wrap(th - mop[intake] + 360) - 360;
    if (std::fabs(d) >= dur[intake] / 2) return 0;
    return lmax[intake] * std::pow(std::cos(d / (dur[intake] / 2) * PI / 2), lexp);
  }
  // effective flow area of both valves [m2]; discharge coefficient vs lift/diameter as in the project generator
  double area(double th, bool intake) const {
    double L = lift(th, intake), D = dia[intake];
    if (L <= 0.01) return 0;
    double r = L / D, cd;
    if (cdt[intake].step > 0) cd = cdt[intake](L);
    else if (intake) cd = r < 0.05 ? 5.0 * r : r < 0.15 ? 0.25 + 3.3 * (r - 0.05) : r < 0.25 ? 0.58 + 1.4 * (r - 0.15)
                   : r < 0.35 ? 0.72 - 0.4 * (r - 0.25) : 0.68 - 0.1 * std::min(1.0, (r - 0.35) / 0.10);
    else cd = r < 0.05 ? 4.5 * r : r < 0.15 ? 0.225 + 3.25 * (r - 0.05) : r < 0.25 ? 0.55 + 2.5 * (r - 0.15)
                   : r < 0.35 ? 0.80 + 0.7 * (r - 0.25) : 0.87 + 0.3 * std::min(1.0, (r - 0.35) / 0.10);
    double a = 2 * cd * PI / 4 * D * D * 1e-6;
    return ccap > 0 ? std::min(a, 2 * ccap * PI * D * L * 1e-6) : a;
  }
  double wiebe(double th) const {
    double d = wrap(th - w0);
    if (d >= 360) return 0;
    if (d >= wd) return 1;
    return 1 - std::exp(-wa * std::pow(d / wd, wm + 1));
  }
};

// ---------------------------------------------------------------- airbox as a 3D grid: small pressure waves in still air
// Cells of size dx hold the pressure above ambient, faces between two air cells hold the velocity. Walls: no face. The filter is the
// sheet of faces between the dirty and the clean side, with a pressure drop proportional to the velocity through it.
// A port is a set of cells that exchanges gas with a pipe end: the pipe sees their mean pressure, its mass flow is spread over them.
// Mass is kept exactly (what the pipes hand over = change of the box's content). Gas temperature and composition are not followed:
// the box always returns fresh air at ambient temperature, as the constant-pressure inlet (airbox=0) does.
struct Box3 {
  int nx = 0, ny = 0, nz = 0, nport = 0; double dx = 0, rho = 0, c = 0, sigma = 0, dtmax = 0;
  std::vector<double> p, u, p0, u0; std::vector<int> fa, fb; size_t nfilt = 0;   // faces: the first nfilt are filter faces; p0, u0: state kept by the caller
  std::vector<std::vector<int>> port;                                     // cells of each port; the last one is the whole clean side
  double clean_l = 0, dirty_l = 0;
  void load(const std::string& path, double rho_, double c_, double sigma_) {
    std::ifstream f(path);
    if (!f) throw std::runtime_error("cannot open box_grid " + path);
    std::string tag, line; int np = 0;
    f >> tag >> nx >> ny >> nz >> dx >> np;
    if (tag != "LVBOX1" || nx < 3 || ny < 3 || nz < 3 || !(dx > 0) || np < 7) throw std::runtime_error("box_grid: not a grid file of this kernel: " + path);
    std::getline(f, line);
    std::vector<unsigned char> code; code.reserve((size_t)nx * ny * nz);
    while (std::getline(f, line)) {
      if (line.empty() || line[0] == '#') continue;
      std::istringstream ss(line); int cd; long n;
      if (!(ss >> cd >> n)) throw std::runtime_error("box_grid: bad line in " + path);
      code.insert(code.end(), (size_t)n, (unsigned char)cd);
    }
    if (code.size() != (size_t)nx * ny * nz) throw std::runtime_error("box_grid: cell count does not match the header in " + path);
    rho = rho_; c = c_; sigma = sigma_; nport = np + 1;
    auto dirty = [&](int i) { return code[i] == 2 || code[i] == 16 + np - 1; };   // the inlet port (the last one in the file) is on the dirty side
    port.assign(nport, {});
    p.assign(code.size(), 0.0);
    std::vector<int> a2, b2;
    for (int i = 0; i < nx; ++i) for (int j = 0; j < ny; ++j) for (int k = 0; k < nz; ++k) {
      const int id = (i * ny + j) * nz + k;
      if (!code[id]) continue;
      if ((i == 0 || i == nx - 1 || j == 0 || j == ny - 1 || k == 0 || k == nz - 1)) throw std::runtime_error("box_grid: air cell on the edge of the grid");
      if (code[id] >= 16) port[code[id] - 16].push_back(id);
      if (dirty(id)) dirty_l += dx * dx * dx * 1e3; else { clean_l += dx * dx * dx * 1e3; port[np].push_back(id); }
      const int nb[3] = {id + ny * nz, id + nz, id + 1};
      for (int d = 0; d < 3; ++d) {
        if (!code[nb[d]]) continue;
        if (dirty(id) != dirty(nb[d])) { if (d == 1) { fa.push_back(id); fb.push_back(nb[d]); } }   // through the filter plane only
        else { a2.push_back(id); b2.push_back(nb[d]); }
      }
    }
    nfilt = fa.size();
    fa.insert(fa.end(), a2.begin(), a2.end()); fb.insert(fb.end(), b2.begin(), b2.end());
    u.assign(fa.size(), 0.0);
    for (int k = 0; k < nport; ++k) if (port[k].empty()) throw std::runtime_error("box_grid: a port has no cells");
    if (!nfilt) throw std::runtime_error("box_grid: no filter faces between the dirty and the clean side");
    dtmax = 0.99 * dx / (c * std::sqrt(3.0));
  }
  double pport(int k) const { double s = 0; for (int id : port[k]) s += p[id]; return s / port[k].size(); }
  double excessMass() const { double s = 0; for (double x : p) s += x; return s * dx * dx * dx / (c * c); }
  // advance by dt with constant mass flows md [kg/s] into the ports.
  // term: the round inlet lets waves leave without reflection (only for the check against the November run, which had this end)
  void advance(double dt, const std::vector<double>& md, bool term = false) {
    const int n = std::max(1, (int)std::ceil(dt / dtmax)); const double h = dt / n;
    const double ku = h / (rho * dx), kp = rho * c * c * h / dx, a = sigma * h / (2 * rho * dx);
    for (int s = 0; s < n; ++s) {
      const size_t nf = fa.size();
      for (size_t f = 0; f < nfilt; ++f) u[f] = (u[f] * (1 - a) - ku * (p[fb[f]] - p[fa[f]])) / (1 + a);
      for (size_t f = nfilt; f < nf; ++f) u[f] -= ku * (p[fb[f]] - p[fa[f]]);
      for (size_t f = 0; f < nf; ++f) { const double d = kp * u[f]; p[fa[f]] -= d; p[fb[f]] += d; }
      for (int k = 0; k < nport; ++k) {
        if (md[k] == 0) continue;
        const double d = c * c * h * md[k] / (port[k].size() * dx * dx * dx);
        for (int id : port[k]) p[id] += d;
      }
      if (term) for (int id : port[nport - 2]) p[id] /= 1 + c * h / dx;
    }
  }
};

// ---------------------------------------------------------------- model
struct Model {
  Engine E; Par P;
  std::vector<Pipe> duct, byp, nose, notch, box, trumpet, runner, rail, tap, ret, prim, col, mid, xsec, post, rear, res, out, hx, pass, tail;
  std::vector<Cyl> cyl; std::vector<Vol> vols; Vol amb_in, amb_ex;   // vols: catalyst cans or muffler chambers, airbox
  // airbox=3: the grid, what each port shows to its pipe end, the mass flows of the step, the enthalpy handed over.
  // The grid takes part in the two stages of a step as the pipes do: the first stage sees the grid at the start of the step; the grid is
  // then advanced by the step with the first stage's mass flows, which is what the second stage sees; at the end the grid is advanced
  // from its state at the start of the step with the mean of the two stages' flows (the same weights as the pipes' own update).
  Box3 b3; std::vector<Vol> b3v; std::vector<double> b3m, b3q; double b3U = 0, b3pa = 0, b3Ta = 0;
  void b3show() { for (int k = 0; k < b3.nport; ++k) { Vol& v = b3v[k]; v.p = b3pa + b3.pport(k); v.T = b3Ta * std::pow(v.p / b3pa, (G_A - 1) / G_A); v.Y = 0; } }
  Junction jc[2]; std::vector<Junction> jx, jh, jr;   // collectors; crosspipe (one 4-way junction or two joints); H-pipe tees
  struct EndLink { Pipe* p; int side; Vol* v; double area = -1; };  // pipe end <-> volume; area: -1 = open end, 0 = wall
  struct Port { Pipe* p; int side; int i0, i1; Vol v; Pipe* into; double area = -1; };   // pipe end opening sideways into cells [i0, i1) of another pipe; area as in EndLink
  std::vector<Port> ports;
  void sideways(Pipe* p, int side, Pipe& into, double x, double width, double area = -1) {   // opening of the given width centred at x of the other pipe
    int i0 = std::min(into.n - 1, std::max(0, (int)std::lround((x - width / 2) / into.dx)));
    int i1 = std::min(into.n, std::max(i0 + 1, (int)std::lround((x + width / 2) / into.dx)));
    ports.push_back({p, side, i0, i1, Vol(), &into, area});
  }
  struct VolLink { Vol* a; Vol* b; double area; };
  std::vector<EndLink> ends; std::vector<VolLink> links;
  std::vector<std::pair<Pipe*, Pipe*>> steps;     // sudden change of pipe area: right end of first -> left end of second
  double a_thr = 0, a_icv = 0, a_tail = 0, t = 0, theta0 = 0, Tcw = 0, afr = 0, lambda = 0, lhv = 0, cfl = 0;
  explicit Model(const Par& p) : E(p), P(p) {
    const double mm = 1e-3, pa = P("p_amb"), Ta = P("T_amb");
    static const int order[6] = {1, 5, 3, 6, 2, 4};
    double ro = P("ro"), cd = P("cd_thr") + (P("cd_wot") - P("cd_thr")) * ro / 100;
    const bool has_rail = P("rail") != 0;
    if (!has_rail && P("icv_mm2") > 0) throw std::runtime_error("icv_mm2 needs rail=1: the idle valve feeds the rail");
    // the idle valve takes its share of the DME area first; with a_thr_mm2 given, the throttle area is that value and the valve's is icv_mm2
    const double a_lls = P("a_thr_mm2") >= 0 ? P("icv_mm2") : std::min(P("icv_mm2"), ro / 100 * P("ro_factor") * P("a_ecu_mm2"));
    a_thr = P("a_thr_mm2") >= 0 ? P("a_thr_mm2") * 1e-6 : std::max(0.0, cd * ro / 100 * P("ro_factor") * P("a_ecu_mm2") / 6 * 1e-6 - cd * a_lls / 6 * 1e-6);
    a_icv = cd * a_lls * 1e-6;
    a_tail = P("tail_mm2") * 1e-6; Tcw = P("T_cylwall"); afr = P("afr"); lambda = P("lambda"); lhv = P("lhv"); cfl = P("cfl");
    double d_itb = P("bore_itb") * mm, d_inv = std::sqrt(2.0) * P("in_dia") * P("throat") * mm, d_exv = std::sqrt(2.0) * P("ex_dia") * P("throat") * mm;
    const bool full = P("exhaust") != 0;
    trumpet.resize(6); runner.resize(6); prim.resize(6); col.resize(2); mid.resize(2); cyl.resize(6);
    const int airbox = (int)P("airbox");
    vols.resize(airbox == 1 ? 3 : 2);
    const int flap = (int)P("flap");
    if (flap && airbox != 1 && airbox != 3) throw std::runtime_error("flap needs airbox=1 or airbox=3");
    if (flap && !(P("byp_d") > 0 && P("byp_len") > 0)) throw std::runtime_error("flap needs byp_d and byp_len (the pipe that stays open)");
    const bool hpipe = full && P("h_pipe") != 0;   // h_pipe 0: no balance pipe between the banks (for sensitivity checks)
    const bool rjoin = full && P("res_join") != 0;
    if (full) { post.resize(2); rear.resize(2); res.resize(rjoin ? 4 : 2); jr.resize(rjoin ? 1 : 0); out.resize(2); hx.resize(hpipe ? 1 : 0); pass.resize(2); tail.resize(2); jh.resize(2); }
    amb_in.name = "ambient_in"; amb_in.fixed = true; amb_in.p = pa; amb_in.T = Ta; amb_in.Y = 0;
    amb_ex = amb_in; amb_ex.name = "ambient_ex";
    for (int i = 0; i < 6; ++i) {
      std::string k = std::to_string(i + 1);
      trumpet[i].build("trumpet" + k, {{0, P("trumpet_d0") * mm}, {P("trumpet_len") * mm, d_itb}}, {{1e9, P("Tw_in")}}, P("dx_in"));
      double lr = P("runner_len") * mm, lp = P("port_in_len") * mm;   // twin ports as one pipe of the summed area
      runner[i].build("runner" + k, {{0, d_itb}, {lr, d_itb}, {lr + lp, d_inv}}, {{lr, P("Tw_in")}, {1e9, P("Tw_inport")}}, P("dx_in"));
      double le = P("port_ex_len") * mm, lh = P("prim_len") * mm;
      prim[i].build("primary" + k, {{0, d_exv}, {le, P("prim_d") * mm}, {le + lh, P("prim_d") * mm}}, {{le, P("Tw_export")}, {1e9, P("Tw_prim")}}, P("dx_ex"));
      trumpet[i].fill(pa, P("Tw_in"), 0); runner[i].fill(pa, P("Tw_in"), 0); prim[i].fill(pa, 900, 1);
      for (int j = 0; j < 6; ++j) if (order[j] == i + 1) cyl[i].phase = 120.0 * j;
      cyl[i].v.name = "cyl" + k;
    }
    if (airbox) {   // inlet duct: round inlet flaring to the filter slot, one tapered pipe of the same areas (airbox 3: straight, outside the round inlet)
      const double de = airbox == 3 ? P("duct_d") * mm : std::sqrt(4 * P("duct_exit_w") * P("duct_exit_h") / PI) * mm, l0 = P("duct_end") * mm;
      duct.resize(1);
      if (P("duct_d0") > 0) {   // bell mouth: wide at the open air, narrowing to duct_d
        if (airbox != 3) throw std::runtime_error("duct_d0 needs airbox=3");
        const double lf = P("duct_flare") > 0 ? P("duct_flare") * mm : P("duct_len") * mm;
        if (lf > P("duct_len") * mm + 1e-12) throw std::runtime_error("duct_flare is longer than duct_len");
        duct[0].build("duct", {{0, P("duct_d0") * mm}, {l0, P("duct_d0") * mm}, {l0 + lf, de}, {l0 + P("duct_len") * mm, de}}, {{1e9, Ta}}, P("dx_in"));
      } else
      duct[0].build("duct", {{0, P("duct_d") * mm}, {l0, P("duct_d") * mm}, {l0 + P("duct_len") * mm, de}}, {{1e9, Ta}}, P("dx_in"));
      duct[0].fill(pa, Ta, 0);
      ends.push_back({&duct[0], 0, &amb_in});
      if (flap) {
        byp.resize(1);
        byp[0].build("flap_bypass", {{0, P("byp_d") * mm}, {P("byp_len") * mm, P("byp_d") * mm}}, {{1e9, Ta}}, P("dx_in"));
        byp[0].fill(pa, Ta, 0);
        ends.push_back({&byp[0], 0, &amb_in});
      }
      if (P("nose_len") > 0) {
        if (airbox != 3) throw std::runtime_error("nose_len needs airbox=3");
        if (!(P("nose_d0") > 0 && P("nose_d1") > 0)) throw std::runtime_error("nose_len needs nose_d0 and nose_d1");
        const double lt = P("nose_tube_len") * mm, ln = P("nose_len") * mm;
        if (lt > 0 && !(P("nose_tube_d") > 0)) throw std::runtime_error("nose_tube_len needs nose_tube_d");
        nose.resize(1);
        if (lt > 0) nose[0].build("nose", {{0, P("nose_tube_d") * mm}, {lt, P("nose_d0") * mm}, {lt + ln, P("nose_d1") * mm}}, {{1e9, Ta}}, P("dx_in"));
        else nose[0].build("nose", {{0, P("nose_d0") * mm}, {ln, P("nose_d1") * mm}}, {{1e9, Ta}}, P("dx_in"));
        nose[0].fill(pa, Ta, 0);
        ends.push_back({&nose[0], 0, &amb_in});
        if (P("nose_notch_d") > 0) {
          if (!(P("nose_notch_len") > 0)) throw std::runtime_error("nose_notch_d needs nose_notch_len");
          const double dn = P("nose_notch_d") * mm;
          notch.resize(1);
          notch[0].build("nose_notch", {{0, dn}, {P("nose_notch_len") * mm, dn}}, {{1e9, Ta}}, P("dx_in"));
          notch[0].fill(pa, Ta, 0);
          ends.push_back({&notch[0], 0, &amb_in});
          sideways(&notch[0], 1, nose[0], lt + dn / 2, dn);
        }
      }
    }
    Vol* boxv = &amb_in;   // what the trumpets of cylinders and the idle valve hose open into (airbox 2: ports instead)
    if (airbox == 1) {
      vols[2].name = "airbox"; vols[2].set(pa, Ta, 0, P("box_vol_l") * 1e-3);
      ends.push_back({&duct[0], 1, &vols[2], flap == 1 ? 0.0 : -1.0});
      if (flap) ends.push_back({&byp[0], 1, &vols[2]});
      boxv = &vols[2];
    } else if (airbox == 3) {
      b3pa = pa; b3Ta = Ta;
      b3.load(P.s.at("box_grid"), pa / (R_A * Ta), std::sqrt(G_A * R_A * Ta), P("box_sigma"));
      if (b3.nport != 8) throw std::runtime_error("box_grid: expected six trumpet ports and the inlet");
      b3v.resize(b3.nport); b3m.assign(b3.nport, 0.0);
      for (int k = 0; k < b3.nport; ++k) { b3v[k].fixed = true; b3v[k].name = "airbox port " + std::to_string(k + 1); }
      b3show();
      ends.push_back({&duct[0], 1, &b3v[6], flap == 1 ? 0.0 : -1.0});
      if (flap) ends.push_back({&byp[0], 1, &b3v[6]});
      if (!nose.empty()) ends.push_back({&nose[0], 1, &b3v[6], flap == 1 ? 0.0 : -1.0});
      boxv = &b3v[7];
    } else if (airbox == 2) {   // a pipe along the cylinder row with the box volume, closed at both ends
      const double lb = P("box_len") * mm, db = std::sqrt(4 * P("box_vol_l") * 1e-3 / (PI * lb));
      box.resize(1);
      box[0].build("airbox", {{0, db}, {lb, db}}, {{1e9, Ta}}, P("dx_in"));
      box[0].fill(pa, Ta, 0);
      ends.push_back({&box[0], 0, &amb_in, 0}); ends.push_back({&box[0], 1, &amb_in, 0});
      ports.push_back({&duct[0], 1, 0, box[0].n, Vol(), &box[0]});   // the filter slot spans the row
    }
    for (int i = 0; i < 6; ++i) {   // trumpet mouths
      if (airbox == 2) {
        const double x = ((P("box_len") - 5 * P("cyl_pitch")) / 2 + P("cyl_pitch") * i) * mm, r = P("trumpet_d0") / 2 * mm, dxb = box[0].dx;
        int i0 = std::max(0, (int)std::lround((x - r) / dxb)), i1 = std::min(box[0].n, (int)std::lround((x + r) / dxb));
        ports.push_back({&trumpet[i], 0, i0, std::max(i1, i0 + 1), Vol(), &box[0]});
      } else ends.push_back({&trumpet[i], 0, airbox == 3 ? &b3v[i] : boxv});
    }
    if (has_rail) {   // rail closed at both ends; branch pipes and return hose open into it sideways, branch pipes into the runners sideways
      const double lr = P("rail_len") * mm, dt = P("tap_d") * mm, dh = P("ret_d") * mm, Tw = P("Tw_in"), dxr = P("dx_in");
      rail.resize(1); tap.resize(6); ret.resize(1);
      rail[0].build("rail", {{0, P("rail_d") * mm}, {lr, P("rail_d") * mm}}, {{1e9, Tw}}, dxr);
      ret[0].build("icv_return", {{0, dh}, {P("ret_len") * mm, dh}}, {{1e9, Tw}}, dxr);
      rail[0].fill(pa, Tw, 0); ret[0].fill(pa, Tw, 0);
      ends.push_back({&rail[0], 0, &amb_in, 0}); ends.push_back({&rail[0], 1, &amb_in, 0});
      for (int i = 0; i < 6; ++i) {
        tap[i].build("branch" + std::to_string(i + 1), {{0, dt}, {P("tap_len") * mm, dt}}, {{1e9, Tw}}, dxr);
        tap[i].fill(pa, Tw, 0);
        sideways(&tap[i], 0, runner[i], P("tap_x") * mm, dt);
        sideways(&tap[i], 1, rail[0], lr * i / 5, dt);
      }
      sideways(&ret[0], 0, rail[0], lr / 2, dh);
      if (airbox == 2) sideways(&ret[0], 1, box[0], P("box_len") * mm / 2, dh, a_icv);   // idle valve at the airbox end of the hose
      else ends.push_back({&ret[0], 1, boxv, a_icv});
    }
    for (auto& s : ports) s.v.name = s.into->name + " at " + s.p->name;
    const bool merge_c = P("merge") == 1 || P("merge") == 2, merge_x = P("merge") == 1 || P("merge") == 3;
    const int xp = merge_x && P("xpipe") == 1 ? 2 : (int)P("xpipe");
    if (xp == 2) {   // measured crosspipe: both pipes merge into a short common section of twice the area
      xsec.resize(1); jx.resize(2);
      double d2 = std::sqrt(2.0) * P("sec_d") * mm;
      xsec[0].build("crosspipe", {{0, d2}, {P("xsec_len") * mm, d2}}, {{1e9, P("Tw_sec")}}, P("dx_ex"));
      xsec[0].fill(pa, 750, 1);
      jx[0].ends.push_back({&xsec[0], 0}); jx[1].ends.push_back({&xsec[0], 1});
      if (merge_x) jx[0].common = jx[1].common = 0;
    }
    for (int b = 0; b < 2; ++b) {
      const std::string sd = b ? "R" : "L";
      double lc = P("col_len") * mm, ls = ((b && P("sec_len_r") >= 0 ? P("sec_len_r") : P("sec_len")) + P("ex_delay")) * mm, cone = 0.04;   // collector body, 40 mm cone, front pipe
      col[b].build("collector" + sd, {{0, P("col_d") * mm}, {lc - cone / 2, P("col_d") * mm}, {lc + cone / 2, P("sec_d") * mm}, {lc + ls, P("sec_d") * mm}},
                   {{lc, P("Tw_col")}, {1e9, P("Tw_sec")}}, P("dx_ex"));
      const double ds = P("sec_d") * mm, d2 = P("sec2_d") * mm, lm = P("mid_len") * mm;
      if (full) {   // crosspipe -> taper -> catalyst | post-cat pipe -> H tee -> pipe | resonator | pipe -> muffler chamber A   ( | = step in area)
        const double dc = P("cat_d") * mm, dr = P("res_d") * mm, dxe = P("dx_ex"), Twr = P("Tw_rear");
        double x1 = lm + P("cat_taper") * mm, x2 = x1 + P("cat_len") * mm, lp = P("post_cat_len") * mm;
        mid[b].build("mid" + sd, {{0, ds}, {lm, ds}, {x1, dc}, {x2, dc}}, {{x1, P("Tw_sec")}, {1e9, P("Tw_cat")}}, dxe);
        if (P("cat_cpsi") > 0) {   // square channels: dp/L = 28.45 mu u_channel / dh^2, Nu = 2.98; u_channel = u / open frontal area
          const double pitch = 0.0254 / std::sqrt(P("cat_cpsi")), dh = pitch - P("cat_wall") * mm, ofa = sqr(dh / pitch);
          Pipe& m = mid[b]; m.Ks.assign(m.n, 0); m.Hs.assign(m.n, 0); m.Ts.assign(m.n, P("Tw_cat"));
          for (int i = 0; i < m.n; ++i) if ((i + 0.5) * m.dx > x1) { m.Ks[i] = 28.45 / (ofa * dh * dh); m.Hs[i] = 4 * 2.98 * ofa / (dh * dh); }
        }
        post[b].build("post" + sd, {{0, ds}, {lp - 0.02, ds}, {lp + 0.02, d2}, {lp + P("h_offset") * mm, d2}}, {{1e9, Twr}}, dxe);
        rear[b].build("rear" + sd, {{0, d2}, {(P("h_len") + P("res_offset")) * mm, d2}}, {{1e9, Twr}}, dxe);
        const double lr = P("res_len") * mm * (rjoin ? 0.5 : 1.0);
        res[b].build("resonator" + sd, {{0, dr}, {lr, dr}}, {{1e9, Twr}}, dxe);
        out[b].build("out" + sd, {{0, d2}, {P("rear_tail_len") * mm, d2}}, {{1e9, Twr}}, dxe);
        for (Pipe* q : {&post[b], &rear[b], &res[b], &out[b]}) q->fill(pa, 650, 1);
        steps.push_back({&mid[b], &post[b]}); steps.push_back({&rear[b], &res[b]});
        if (rjoin) {   // second half of the chamber; the four half-chamber ends meet in one junction of equal pressure
          res[2 + b].build("resonator2" + sd, {{0, dr}, {lr, dr}}, {{1e9, Twr}}, dxe); res[2 + b].fill(pa, 650, 1);
          jr[0].ends.push_back({&res[b], 1}); jr[0].ends.push_back({&res[2 + b], 0});
        }
        steps.push_back({&res[rjoin ? 2 + b : b], &out[b]});
        jh[b].ends = {{&post[b], 1}, {&rear[b], 0}};
        if (hpipe) jh[b].ends.push_back({&hx[0], b});
      } else {
        mid[b].build("mid" + sd, {{0, ds}, {lm, ds}}, {{1e9, P("Tw_sec")}}, P("dx_ex"));
        vols[b].name = "cat" + sd; vols[b].set(pa, 700, 1, P("cat_vol_l") * 1e-3);
        ends.push_back({&mid[b], 1, &vols[b]}); links.push_back({&vols[b], &amb_ex, a_tail});
      }
      col[b].fill(pa, 800, 1); mid[b].fill(pa, 700, 1);
      for (int i = 0; i < 3; ++i) jc[b].ends.push_back({&prim[3 * b + i], 1});
      jc[b].ends.push_back({&col[b], 0});
      if (merge_c) jc[b].common = 3;
      if (xp == 2) { jx[0].ends.push_back({&col[b], 1}); jx[1].ends.push_back({&mid[b], 0}); }
      else if (xp == 1) { jx.resize(1); jx[0].ends.push_back({&col[b], 1}); jx[0].ends.push_back({&mid[b], 0}); }
      else { jx.resize(2); jx[b].ends = {{&col[b], 1}, {&mid[b], 0}}; }
    }
    if (full) {
      const double d2 = P("sec2_d") * mm, dp = P("pass_d") * mm, dt = P("tail_d") * mm, vm = P("muf_vol_l") * 1e-3;
      const double dhx = P("h_cross_d") > 0 ? P("h_cross_d") * mm : d2;
      if (hpipe) { hx[0].build("h_cross", {{0, dhx}, {P("h_cross_len") * mm, dhx}}, {{1e9, P("Tw_rear")}}, P("dx_ex")); hx[0].fill(pa, 650, 1); }
      vols[0].name = "muffler_A"; vols[0].set(pa, 650, 1, vm * P("muf_split"));
      vols[1].name = "muffler_B"; vols[1].set(pa, 650, 1, vm * (1 - P("muf_split")));
      for (int k = 0; k < 2; ++k) {
        pass[k].build(k ? "pass2" : "pass1", {{0, dp}, {P(k ? "pass2_len" : "pass1_len") * mm, dp}}, {{1e9, P("Tw_rear")}}, P("dx_ex"));
        tail[k].build(k ? "tail2" : "tail1", {{0, dt}, {P("tail_len") * mm, dt}}, {{1e9, P("Tw_rear")}}, P("dx_ex"));
        pass[k].fill(pa, 650, 1); tail[k].fill(pa, 650, 1);
        ends.push_back({&out[k], 1, &vols[0]});
        ends.push_back({&pass[k], 0, &vols[0]}); ends.push_back({&pass[k], 1, &vols[1]});
        ends.push_back({&tail[k], 0, &vols[1]}); ends.push_back({&tail[k], 1, &amb_ex});
      }
    }
    for (int i = 0; i < 6; ++i) cyl[i].v.set(pa, 350, 0, E.vol(-cyl[i].phase));
  }
  std::vector<Pipe*> pipes() {
    std::vector<Pipe*> r;
    for (auto* g : {&duct, &byp, &nose, &notch, &box, &trumpet, &runner, &rail, &tap, &ret, &prim, &col, &mid, &xsec, &post, &rear, &res, &out, &hx, &pass, &tail}) for (auto& p : *g) r.push_back(&p);
    return r;
  }
  double theta(double tt) const { return theta0 + E.omega * 180 / PI * tt; }
  double stableDt() {
    double m = 1e9;
    for (Pipe* p : pipes()) for (int i = 0; i < p->n; ++i) m = std::min(m, p->dx / (std::fabs(p->u[i]) + p->c[i]));
    // airbox=3: the cells in front of a trumpet lip hold less air than the first cell of the trumpet, and the exchange between the two is
    // explicit. It was unstable at c dt / (cell size of the grid) = 0.9 and stable at 0.67 and below; box_cfl (default 0.5) keeps the step under that.
    return b3.nport ? std::min(cfl * m, P("box_cfl") * b3.dx / b3.c) : cfl * m;
  }
  // time derivative of everything at time tt (pipes: dQ, volumes: dma/dmb/dU)
  void rates(double tt) {
    t_now = tt;
    for (Pipe* p : pipes()) p->prim();
    for (auto& c : cyl) { c.v.V = E.vol(theta(tt) - c.phase); c.v.update(); c.v.dma = c.v.dmb = c.v.dU = 0; }
    for (auto& v : vols) { v.update(); v.dma = v.dmb = v.dU = 0; }
    amb_in.dma = amb_in.dmb = amb_in.dU = 0; amb_ex.dma = amb_ex.dmb = amb_ex.dU = 0;
    for (auto& v : b3v) v.dma = v.dmb = v.dU = 0;
    for (int i = 0; i < 6; ++i) {
      double th = Engine::wrap(theta(tt) - cyl[i].phase);
      orifice(&trumpet[i], &runner[i], a_thr);
      endVol(&runner[i], 1, cyl[i].v, E.area(th, true));
      endVol(&prim[i], 0, cyl[i].v, E.area(th, false));
      // work and Woschni wall heat
      Vol& v = cyl[i].v; Cyl& c = cyl[i];
      bool open = E.area(th, true) > 0 || E.area(th, false) > 0;
      double sp = 2 * E.S * E.rpm / 60, w = (open ? 6.18 : 2.28) * sp;
      double d = Engine::wrap(th - E.w0);
      if (!open && d < 180 && c.m_air_ivc > 0) {
        double pmot = c.p_ivc * std::pow(c.V_ivc / v.V, 1.35);
        w += 3.24e-3 * E.Vd * c.T_ivc / (c.p_ivc * c.V_ivc) * std::max(0.0, v.p - pmot);
      }
      double h = 3.26 * std::pow(E.B, -0.2) * std::pow(v.p * 1e-3, 0.8) * std::pow(v.T, -0.55) * std::pow(w, 0.8);
      double Aw = 2.2 * PI / 4 * E.B * E.B + PI * E.B * E.x(th);
      c.heat = h * Aw * (v.T - Tcw); c.work = v.p * E.dvol(th);
      v.dU -= c.work + c.heat;
    }
    junction(jc[0]); junction(jc[1]);
    for (auto& j : jx) junction(j);
    for (auto& j : jh) junction(j);
    for (auto& j : jr) junction(j);
    for (auto& st : steps) orifice(st.first, st.second, 1.0);   // throat = the smaller pipe: contraction without loss, expansion without pressure recovery
    for (auto& e : ends) endVol(e.p, e.side, *e.v, e.area >= 0 ? e.area : e.side ? e.p->Af[e.p->n] : e.p->Af[0]);
    for (auto& l : links) volOrifice(*l.a, *l.b, l.area);
    for (auto& s : ports) {   // the cells of the other pipe in front of the opening act as its volume
      const Pipe& B = *s.into; Vol& v = s.v;
      double m = 0, mb = 0, U = 0; v.V = 0;
      for (int i = s.i0; i < s.i1; ++i) { const double* q = &B.Q[4 * i]; m += q[0]; mb += q[3]; U += q[2] - 0.5 * q[1] * q[1] / q[0]; v.V += B.Vc[i]; }
      v.ma = m - mb; v.mb = mb; v.U = U; v.update(); v.dma = v.dmb = v.dU = 0;
      endVol(s.p, s.side, v, s.area >= 0 ? s.area : s.side ? s.p->Af[s.p->n] : s.p->Af[0]);
    }
    for (Pipe* p : pipes()) {
      const int n = p->n; double F[4], Fp[4] = {p->FL[0], p->FL[1], p->FL[2], p->FL[3]};
      p->heat = 0;
      for (int i = 0; i < n; ++i) {
        if (i < n - 1) {
          double L[4], R[4]; const double* a[4] = {p->rho.data(), p->u.data(), p->p.data(), p->Y.data()};
          for (int q = 0; q < 4; ++q) {
            double sl = (i > 0) ? minmod(a[q][i] - a[q][i - 1], a[q][i + 1] - a[q][i]) : 0.0;
            double sr = (i + 2 < n) ? minmod(a[q][i + 1] - a[q][i], a[q][i + 2] - a[q][i + 1]) : 0.0;
            L[q] = a[q][i] + 0.5 * sl; R[q] = a[q][i + 1] - 0.5 * sr;
          }
          hllc(L, R, F);
          for (int q = 0; q < 4; ++q) F[q] *= p->Af[i + 1];
        } else for (int q = 0; q < 4; ++q) F[q] = p->FR[q];
        double* d = &p->dQ[4 * i];
        for (int q = 0; q < 4; ++q) d[q] = Fp[q] - F[q];
        // wall pressure on the taper, friction, wall heat (Reynolds analogy)
        Mix g(p->Y[i]);
        double D = p->Dc[i], mu = 1.458e-6 * p->T[i] * std::sqrt(p->T[i]) / (p->T[i] + 110.4);   // Sutherland
        double Re = std::max(1.0, p->rho[i] * std::fabs(p->u[i]) * D / mu);
        double fr = std::max(64.0 / Re, 0.316 / std::sqrt(std::sqrt(Re)));                           // laminar / Blasius
        double wet = PI * D * p->dx, q = fr / 8 * p->rho[i] * std::fabs(p->u[i]) * g.cp * (p->Tw[i] - p->T[i]) * wet;
        d[1] += p->p[i] * (p->Af[i + 1] - p->Af[i]) - fr / 8 * p->rho[i] * p->u[i] * std::fabs(p->u[i]) * wet;
        d[2] += q; p->heat += q;
        if (!p->Ks.empty() && p->Ks[i] > 0) {   // catalyst substrate
          double qs = p->Hs[i] * mu * g.cp / 0.7 * (p->Ts[i] - p->T[i]) * p->Vc[i];
          d[1] -= p->Ks[i] * mu * p->u[i] * p->Vc[i]; d[2] += qs; p->heat += qs;
        }
        for (int k = 0; k < 4; ++k) Fp[k] = F[k];
      }
    }
    for (auto& s : ports) {   // hand the port flows to those cells by volume; gas leaving takes its axial momentum along
      Pipe& B = *s.into;
      for (int i = s.i0; i < s.i1; ++i) {
        double w = B.Vc[i] / s.v.V, dm = (s.v.dma + s.v.dmb) * w; double* d = &B.dQ[4 * i];
        d[0] += dm; d[2] += s.v.dU * w; d[3] += s.v.dmb * w;
        if (dm < 0) d[1] += dm * B.u[i];
      }
    }
  }
  // audit accumulators (per cycle)
  double a_mouth = 0;   // air through the trumpet mouths (with a_lls it equals a_in once the airbox filling repeats)
  double a_lls = 0;     // air through the idle valve
  double a_in = 0, a_out = 0, a_fuel = 0, a_heat = 0, a_work = 0, a_Hin = 0, a_Hout = 0, a_q = 0, a_ef = 0;
  double a_prun = 0, a_pcat = 0;   // time integrals of the runner pressure (throttle side) and the pressure upstream of the crosspipe
  double a_Tprim = 0, a_Tsec = 0, T_evo = 0;   // time integrals of gas temperature (primary middle, front pipe middle); cylinder T at exhaust opening
  double a_boxdp = 0;   // airbox=3: largest pressure change at a port of the grid [Pa] (the grid assumes small changes)
  double a_bback = 0;   // burned gas pushed out of the trumpet mouths (it does not come back: the inlet side returns fresh air)
  double sysMass() { double s = 0; for (Pipe* p : pipes()) s += p->mass(); for (auto& c : cyl) s += c.v.ma + c.v.mb; for (auto& v : vols) s += v.ma + v.mb; if (b3.nport) s += b3.excessMass(); return s; }
  double sysEnergy() { double s = b3U; for (Pipe* p : pipes()) s += p->energy(); for (auto& c : cyl) s += c.v.U; for (auto& v : vols) s += v.U; return s; }
  // Record of one cylinder over one cycle: time means in 1 deg bins of its crank angle (0 = gas exchange TDC).
  // Valve flows are positive in the normal direction: intake into the cylinder, exhaust out of it.
  struct Probe { const char* name; Pipe* p; int i; };
  static constexpr int TRC = 10;
  std::vector<Probe> probes; std::vector<double> tr; int tr_cyl = -1; double t_now = 0;
  void traceStart(int k) {
    if (k < 0 || k > 5) throw std::runtime_error("trace_cyl must be 1 to 6");
    tr_cyl = k; const int b = k / 3;
    probes = {{"in_mouth", &trumpet[k], 0}, {"in_port", &runner[k], runner[k].n - 1}, {"ex_port", &prim[k], 0},
              {"prim_end", &prim[k], prim[k].n - 1}, {"front_end", &col[b], col[b].n - 1}, {"after_cross", &mid[b], 0}};
    tr.assign(720 * (1 + TRC + 4 * probes.size()), 0.0);
  }
  void traceAdd(double wdt) {
    const int k = tr_cyl; const Vol& v = cyl[k].v;
    double th = Engine::wrap(theta(t_now) - cyl[k].phase);
    double* r = &tr[(1 + TRC + 4 * probes.size()) * std::min(719, (int)th)];
    const double x[TRC] = {v.p * 1e-5, v.T, (v.ma + v.mb) * 1e3, v.Y, E.area(th, true) * 1e6, E.area(th, false) * 1e6,
                           runner[k].FR[0] * 1e3, runner[k].FR[3] * 1e3, prim[k].FL[0] * 1e3, prim[k].FL[3] * 1e3};
    *r++ += wdt;
    for (double xv : x) *r++ += wdt * xv;
    for (auto& q : probes) { *r++ += wdt * q.p->p[q.i] * 1e-5; *r++ += wdt * q.p->u[q.i]; *r++ += wdt * q.p->rho[q.i]; *r++ += wdt * q.p->c[q.i]; }
  }
  void traceWrite(const std::string& path) const {
    std::FILE* f = std::fopen(path.c_str(), "w");
    if (!f) throw std::runtime_error("cannot write trace " + path);
    std::fprintf(f, "theta_deg,p_cyl_bar,T_cyl_K,m_cyl_g,burned_cyl,A_in_mm2,A_ex_mm2,md_in_gps,md_in_burned_gps,md_ex_gps,md_ex_burned_gps");
    for (auto& q : probes) std::fprintf(f, ",p_%s_bar,u_%s_mps,rho_%s_kgm3,c_%s_mps", q.name, q.name, q.name, q.name);
    std::fprintf(f, "\n");
    const int nc = 1 + TRC + 4 * (int)probes.size();
    for (int k = 0; k < 720; ++k) {
      const double* r = &tr[nc * k];
      if (!(r[0] > 0)) continue;
      std::fprintf(f, "%.1f", k + 0.5 - 360);
      for (int j = 1; j < nc; ++j) std::fprintf(f, ",%.6g", r[j] / r[0]);
      std::fprintf(f, "\n");
    }
    std::fclose(f);
  }
  void accumulate(double wdt) {   // wdt = stage weight x dt
    if (tr_cyl >= 0) traceAdd(wdt);
    a_in -= wdt * (amb_in.dma + amb_in.dmb); a_Hin -= wdt * amb_in.dU;
    a_out += wdt * (amb_ex.dma + amb_ex.dmb); a_Hout += wdt * amb_ex.dU;
    for (int i = 0; i < 6; ++i) { a_prun += wdt * runner[i].p[0] / 6; a_mouth += wdt * trumpet[i].FL[0]; a_bback -= wdt * std::min(0.0, trumpet[i].FL[3]); }
    for (int k = 0; k < b3.nport; ++k) { b3m[k] += wdt * (b3v[k].dma + b3v[k].dmb); b3U += wdt * b3v[k].dU; }
    if (!ret.empty()) a_lls -= wdt * ret[0].FR[0];
    for (auto& p : col) a_pcat += wdt * p.p[p.n - 1] / 2;   // pressure just upstream of the crosspipe
    a_Tprim += wdt * prim[0].T[prim[0].n / 2]; a_Tsec += wdt * col[0].T[col[0].n / 2];
    for (Pipe* p : pipes()) a_heat += wdt * p->heat;
    for (auto& m : mid) for (size_t i = 0; i < m.Ts.size(); ++i) if (m.Ks[i] > 0) m.Ts[i] += wdt / P("cat_tau") * (m.T[i] - m.Ts[i]);
    for (auto& c : cyl) { a_heat -= wdt * c.heat; a_work += wdt * c.work; }
  }
  double step(double tend) {   // one SSP-RK2 step, clipped at tend; returns dt
    auto ps = pipes();
    std::vector<Vol*> vs; for (auto& c : cyl) vs.push_back(&c.v); for (auto& v : vols) vs.push_back(&v);
    for (Pipe* p : ps) p->Q0 = p->Q;
    for (Vol* v : vs) { v->ma0 = v->ma; v->mb0 = v->mb; v->U0 = v->U; }
    if (b3.nport) { b3show(); std::fill(b3m.begin(), b3m.end(), 0.0); for (int k = 0; k < 7; ++k) a_boxdp = std::max(a_boxdp, std::fabs(b3v[k].p - b3pa)); }
    rates(t);
    double dt = std::min(stableDt(), tend - t);
    accumulate(0.5 * dt);
    for (Pipe* p : ps) for (size_t k = 0; k < p->Q.size(); ++k) p->Q[k] = p->Q0[k] + dt * p->dQ[k];
    for (Vol* v : vs) { v->ma += dt * v->dma; v->mb += dt * v->dmb; v->U += dt * v->dU; }
    if (b3.nport) { b3.p0 = b3.p; b3.u0 = b3.u; b3q = b3m; for (double& m : b3q) m /= 0.5 * dt; b3.advance(dt, b3q); b3show(); b3.p = b3.p0; b3.u = b3.u0; }
    rates(t + dt); accumulate(0.5 * dt);
    for (Pipe* p : ps) for (size_t k = 0; k < p->Q.size(); ++k) p->Q[k] = 0.5 * (p->Q0[k] + p->Q[k] + dt * p->dQ[k]);
    for (Vol* v : vs) { v->ma = 0.5 * (v->ma0 + v->ma + dt * v->dma); v->mb = 0.5 * (v->mb0 + v->mb + dt * v->dmb); v->U = 0.5 * (v->U0 + v->U + dt * v->dU); }
    if (b3.nport) { for (double& m : b3m) m /= dt; b3.advance(dt, b3m); }
    // events of this step: intake valve closing, heat release
    for (auto& c : cyl) {
      double th1 = Engine::wrap(theta(t + dt) - c.phase);
      c.v.V = E.vol(th1); c.v.update();
      bool open = E.area(th1, true) > 0;
      if (c.in_open && !open) {
        c.m_air_ivc = c.v.ma; c.m_fuel = c.v.ma / (afr * lambda);
        c.q_tot = std::min(c.m_fuel, c.v.ma / afr) * lhv;
        c.p_ivc = c.v.p; c.V_ivc = c.v.V; c.T_ivc = c.v.T;
        c.rec_air = c.v.ma; c.rec_tot = c.v.ma + c.v.mb; c.rec_p = c.v.p; c.rec_T = c.v.T; ++c.n_ivc;
      }
      c.in_open = open;
      bool exo = E.area(th1, false) > 0;
      if (exo && !c.ex_open && &c == &cyl[0]) T_evo = c.v.T;
      c.ex_open = exo;
      double x = E.wiebe(th1), inc = std::max(0.0, x - c.xb);
      c.xb = x;
      if (inc > 0 && c.m_air_ivc > 0) {
        double mf = c.m_fuel * inc, ef = CV_B * c.v.T * mf, burn = std::min(c.v.ma, c.m_air_ivc * inc);
        c.v.ma -= burn; c.v.mb += burn + mf;
        c.v.U += c.q_tot * inc + ef;
        a_fuel += mf; a_q += c.q_tot * inc; a_ef += ef;
      }
    }
    t += dt;
    return dt;
  }
};

int main(int argc, char** argv) {
  try {
    Par P = defaults();
    auto setkv = [&](const std::string& kv) {
      size_t e = kv.find('=');
      if (e == std::string::npos) throw std::runtime_error("expected key=value, got " + kv);
      std::string k = kv.substr(0, e);
      if (P.s.count(k)) { P.s[k] = kv.substr(e + 1); return; }
      if (!P.v.count(k)) throw std::runtime_error("unknown parameter " + k);
      P.v[k] = std::stod(kv.substr(e + 1));
    };
    bool quiet = false; std::string trace;
    for (int i = 1; i < argc; ++i) {
      std::string a = argv[i];
      if (a == "quiet") { quiet = true; continue; }
      if (a.rfind("trace=", 0) == 0) { trace = a.substr(6); continue; }
      if (a.rfind("deck=", 0) == 0) {
        std::ifstream f(a.substr(5));
        if (!f) throw std::runtime_error("cannot open deck " + a.substr(5));
        std::string line;
        while (std::getline(f, line)) {
          std::istringstream s(line); std::string k, val;
          if (!(s >> k >> val) || k[0] == '#') continue;
          setkv(k + "=" + val);
        }
      } else setkv(a);
    }
    if (!P.s["box_check"].empty()) {   // same air, time step, pulse and inlet end as the November run (acoustics.py)
      Box3 b; b.load(P.s.at("box_grid"), 1.20, 343.0, P("box_sigma"));
      std::FILE* f = std::fopen(P.s["box_check"].c_str(), "w");
      if (!f) throw std::runtime_error("cannot write " + P.s["box_check"]);
      std::fprintf(f, "t_s,Q3_m3s,inlet_Pa,mouth1_Pa,mouth2_Pa,mouth3_Pa,mouth4_Pa,mouth5_Pa,mouth6_Pa\n");
      std::vector<double> md(b.nport, 0.0);
      for (int n = 1; n <= 1400; ++n) {
        const double tt = n * 9e-6, ph = std::min(1.0, tt / 0.00070), q = -1e-3 * sqr(std::sin(PI * ph));
        md[2] = b.rho * q; b.advance(9e-6, md, true);
        std::fprintf(f, "%.6e,%.9e,%.9e", tt, q, b.pport(6));
        for (int k = 0; k < 6; ++k) std::fprintf(f, ",%.9e", b.pport(k));
        std::fprintf(f, "\n");
      }
      std::fclose(f);
      std::printf("BOXCHECK cells_clean_l=%.3f cells_dirty_l=%.3f faces=%zu filter_faces=%zu\n", b.clean_l, b.dirty_l, b.fa.size(), b.nfilt);
      return 0;
    }
    Model M(P);
    const double cyc_s = 120.0 / P("rpm"), mref = P("m_ref_g") * 1e-3;
    int ncells = 0; for (Pipe* p : M.pipes()) ncells += p->n;
    if (!quiet) std::printf("light_ve: rpm %.0f  ro %.3f %%  throttle %.2f mm2/cyl  idle valve %.2f mm2  spreads %.0f/%.0f  cells %d\n",
                            P("rpm"), P("ro"), M.a_thr * 1e6, M.a_icv * 1e6, P("in"), P("ex"), ncells);
    auto t0 = std::chrono::steady_clock::now();
    double prev = -1, ce = 0, worst_bal = 0, worst_ebal = 0; int ok = 0, cycle = 0; long steps = 0; bool conv = false;
    double tr = 0, res = 0, pi = 0, Ti = 0, inl = 0, icv = 0, spread = 0, tailpct = 0, change = 0, prun = 0, pcat = 0, boxfill = 0, bback = 0;
    for (cycle = 1; cycle <= (int)P("cycles"); ++cycle) {
      double m0 = M.sysMass(), e0 = M.sysEnergy(), tend = cycle * cyc_s;
      M.a_boxdp = M.a_bback = M.a_mouth = M.a_lls = M.a_in = M.a_out = M.a_fuel = M.a_heat = M.a_work = M.a_Hin = M.a_Hout = M.a_q = M.a_ef = M.a_prun = M.a_pcat = M.a_Tprim = M.a_Tsec = 0;
      while (M.t < tend - 1e-12) { M.step(tend); ++steps; }
      double m1 = M.sysMass(), thru = std::max(M.a_in, 1e-12);
      double bal = (m1 - m0 - (M.a_in - M.a_out + M.a_fuel)) / thru;
      double ebal = (M.sysEnergy() - e0 - (M.a_Hin - M.a_Hout + M.a_heat - M.a_work + M.a_q + M.a_ef)) / std::max(M.a_q, 1.0);
      worst_bal = std::max(worst_bal, std::fabs(bal)); worst_ebal = std::max(worst_ebal, std::fabs(ebal));
      double sa = 0, st = 0, sp = 0, sT = 0, lo = 1e9, hi = 0; int n = 0;
      for (auto& c : M.cyl) if (c.n_ivc > 0) { sa += c.rec_air; st += c.rec_tot; sp += c.rec_p; sT += c.rec_T; lo = std::min(lo, c.rec_air); hi = std::max(hi, c.rec_air); ++n; }
      if (n == 6) {
        ce = sa / 6 / mref * 100; tr = st / 6 / mref * 100; res = 1 - sa / st; pi = sp / 6; Ti = sT / 6;
        spread = (hi - lo) / (sa / 6) * 100;
      }
      inl = (M.a_mouth + M.a_lls) / 6 / mref * 100; icv = M.a_lls / 6 / mref * 100;
      bback = M.a_bback / 6 / mref * 100;
      boxfill = (M.a_in - M.a_mouth - M.a_lls) / 6 / mref * 100; tailpct = M.a_out / (M.a_in + M.a_fuel) * 100;
      prun = M.a_prun / cyc_s / P("p_amb"); pcat = M.a_pcat / cyc_s - P("p_amb");
      change = prev > 0 ? ce / prev - 1 : 1.0;
      if (!quiet) std::printf("cycle %2d  fresh %6.2f %%  total %6.2f %%  residual %4.1f %%  p_ivc %.3f bar  T_ivc %3.0f K  inlet %6.2f %%  cyl spread %.2f %%  "
                              "change %+.3f %%  mass bal %.1e  energy bal %.1e\n",
                              cycle, ce, tr, res * 100, pi * 1e-5, Ti, inl, spread, change * 100, bal, ebal);
      ok = (prev > 0 && std::fabs(change) < P("tol")) ? ok + 1 : 0;
      prev = ce;
      if (cycle >= (int)P("min_cycles") && ok >= 2) { conv = true; break; }
    }
    if (cycle > (int)P("cycles")) cycle = (int)P("cycles");
    double wall = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::printf("RESULT rpm=%.0f ro=%.4f in=%.1f ex=%.1f a_thr_mm2=%.3f fresh_pct=%.3f total_pct=%.3f residual_pct=%.2f p_ivc_bar=%.4f T_ivc_K=%.1f "
                "inlet_pct=%.3f runner_p_ratio=%.4f backpressure_bar=%.4f T_evo_K=%.0f T_primary_K=%.0f T_frontpipe_K=%.0f airbox_fill_pct=%.3f tail_over_in_pct=%.4f cyl_spread_pct=%.3f last_change_pct=%.4f cycles=%d converged=%d mass_bal=%.2e energy_bal=%.2e "
                "cells=%d steps=%ld wall_s=%.2f s_per_cycle=%.3f a_icv_mm2=%.3f icv_pct=%.3f mouth_burned_pct=%.3f box_dp_max_pa=%.0f\n",
                P("rpm"), P("ro"), P("in"), P("ex"), M.a_thr * 1e6, ce, tr, res * 100, pi * 1e-5, Ti, inl, prun, pcat * 1e-5, M.T_evo, M.a_Tprim / cyc_s, M.a_Tsec / cyc_s, boxfill, tailpct, spread, change * 100, cycle, conv ? 1 : 0,
                worst_bal, worst_ebal, ncells, steps, wall, wall / cycle, M.a_icv * 1e6, icv, bback, M.a_boxdp);
    if (!trace.empty()) {
      M.traceStart((int)P("trace_cyl") - 1);
      for (double tend = M.t + cyc_s; M.t < tend - 1e-12;) M.step(tend);
      M.traceWrite(trace);
    }
    return 0;
  } catch (std::exception& e) {
    std::fprintf(stderr, "ERROR: %s\n", e.what());
    return 1;
  }
}
