"""Minimal scipy-backed stand-in for ortools.linear_solver.pywraplp.
ONLY for running the optimizer tests where `pip install ortools` is impossible.
Implements just the calls optimization/solver.py makes."""
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds


class _Var:
    def __init__(self, s, idx, lb, ub, integer):
        self.s, self.idx, self.lb, self.ub, self.integer, self.val = s, idx, lb, ub, integer, 0.0
    def SetUb(self, ub): self.ub = ub
    def solution_value(self): return self.val


class _Ct:
    def __init__(self, lb, ub): self.lb, self.ub, self.co = lb, ub, {}
    def SetCoefficient(self, v, c): self.co[v.idx] = c


class _Obj:
    def __init__(self): self.co, self.v = {}, 0.0
    def SetCoefficient(self, v, c): self.co[v.idx] = c
    def SetMinimization(self): pass
    def Value(self): return self.v


class Solver:
    OPTIMAL, FEASIBLE, INFEASIBLE = 0, 1, 2
    def __init__(self): self.vars, self.cts, self.obj, self.tl = [], [], _Obj(), 20
    @staticmethod
    def CreateSolver(name): return Solver()
    def SetTimeLimit(self, ms): self.tl = ms / 1000
    def infinity(self): return float("inf")
    def BoolVar(self, n): return self._v(0, 1, True)
    def NumVar(self, lb, ub, n): return self._v(lb, ub, False)
    def _v(self, lb, ub, i):
        v = _Var(self, len(self.vars), lb, ub, i); self.vars.append(v); return v
    def Constraint(self, lb, ub, n=""):
        c = _Ct(lb, ub); self.cts.append(c); return c
    def Objective(self): return self.obj
    def Solve(self):
        n = len(self.vars)
        c = np.zeros(n)
        for i, k in self.obj.co.items(): c[i] = k
        A = np.zeros((len(self.cts), n))
        for r, ct in enumerate(self.cts):
            for i, k in ct.co.items(): A[r, i] = k
        res = milp(c, constraints=LinearConstraint(A, [k.lb for k in self.cts], [k.ub for k in self.cts]),
                   integrality=[1 if v.integer else 0 for v in self.vars],
                   bounds=Bounds([v.lb for v in self.vars], [v.ub for v in self.vars]),
                   options={"time_limit": self.tl})
        if res.x is None: return Solver.INFEASIBLE
        for v, val in zip(self.vars, res.x): v.val = float(val)
        self.obj.v = float(res.fun)
        return Solver.OPTIMAL if res.status == 0 else Solver.FEASIBLE
