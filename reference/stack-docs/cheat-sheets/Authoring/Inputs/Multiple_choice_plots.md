---
title: Plots in multiple-choice inputs
summary: How to use plots (or external images) as MCQ options — they go in the display field only, never the value.
covers: [input-type:radio, input-type:checkbox, input-type:dropdown, maxima:plot]
source: on-demand/Authoring/Inputs/Multiple_choice_plots.md
---

# Plots in MCQ — cheat sheet

An MCQ `value` must be a legitimate CAS object, but `plot(...)` returns a *string URL* of a server-generated image that can't be assessed. So:

## The rule
- **Put the plot command ONLY in the `display` field; make `value` a plain integer.** The PRT then checks the integer (or list of integers) as usual.

```
p1:plot(x,[x,-2,2],[y,-3,3]);
p2:plot(x^2,[x,-2,2],[y,-3,3]);
ta:[[1,true,p1],[2,false,p2],[3,false,p3]];
```

- Switch **Show validation = No** — the "your answer was..." line is meaningless when the value is a bare integer.
- External images work the same way (an `"<img src=...>"` string in `display`), but are fragile — the string is passed through the CAS and easily rejected as invalid, so not recommended.

See [Multiple-choice inputs](Multiple_choice_input.md) for the model-answer format itself.
