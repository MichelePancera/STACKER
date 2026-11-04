---
title: Geometry functions
summary: STACK's Length/Distance/Angle helpers (points as lists) — matching GeoGebra names.
covers: [maxima:Length, maxima:Distance, maxima:Angle]
source: on-demand/CAS/Geometry.md
---

# Geometry functions — cheat sheet

STACK adds geometry helpers (in `stack/maxima/geometry.mac`), mainly for establishing properties with the [GeoGebra input](../Specialist_tools/GeoGebra/index.md). **Names match GeoGebra's** where not already in Maxima. Points/vectors are represented as **lists**.

- `Length(v)` — Euclidean length from the origin to point `v`.
- `Distance(A, B)` — Euclidean distance between points; any dimension.
- `Angle(A, B, C)` — angle at `B` between three points, in **radians, range \(-\pi\) to \(\pi\)** (not \(0\) to \(2\pi\)).
