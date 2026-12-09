> Superseded for the office numbers by the ring rerun in `../missoula-office-ring/` and README: this note used the state footprint.

# Cross-check of the measure lane's office roof.json (bundle rj-904432, claude/missoula-measure 5234770)

Their roof.json (`references/office-example/roof.json`, outline from the fused aerial trace) against the wing fit on the state footprint
(owner facts on, 3-ft cells). Lengths in ft, wings with 1 sigma.

| Line | Measure lane | Wings, state outline | Difference | Wings, their outline (planes' union) |
|---|---|---|---|---|
| ridge | 88.7 | 92.5 +- 3.8 | -3.8 (1.0 sigma) | 83.0 +- 4.4 |
| valley | 22.8 (18.9 + 3.9) | 29.2 +- 4.6 | -6.4 (1.4 sigma) | 11.6 +- 5.4 |
| eave | 145.9 | 137.5 +- 8.7 | +8.4 (1.0 sigma) | 139.8 +- 5.1 |
| rake | 110.8 | 131.8 +- 7.8 | -21.0 (2.7 sigma) | 126.2 +- 9.8 |
| wall flashing | 0 | 0 | | 8.9 |

Valley ends (m, roof.json frame):

| | top (junction J) | bottom |
|---|---|---|
| measure lane west valley | (6.11, -1.44, 4.29) | (1.28, -4.32, 3.04) |
| wings west valley | (6.54, -1.32, 4.47) | (-0.09, -5.36, 2.68) |

What this says:
- The junction J, where the garage ridge meets the main south plane, agrees to 0.45 m. The valley length differs by 2.2 m because the bottom
  end differs by about 1.9 m: it is the crossing of the garage west eave line (x about 1.3 against -0.1) and the main south eave line
  (y about -4.3 against -5.4). Both are outline features. The wings fit on the state footprint takes them from the footprint; the measure lane takes
  them from the aerial trace.
- So the west valley is bounded at the top by the garage ridge end, and at the bottom by the outline at the garage west side and the main
  south eave. The garage ridge's north end only matters through J.
- Refitting with the measure lane's outline (planes' union, cells inside it) moves the fitted junction (3.79, -3.05) and the valley falls to 11.6 ft with 8.9 ft
  of headwall, so the wing topology is not stable against the outline either. Do not read the right-hand column as a better answer; it shows sensitivity.
- Rake: 110.8 (aerial trace) against 131.8 (state footprint) is the outline again (the footprint's rake pieces total 130 ft); it is the one line
  that disagrees by more than 2 sigma.

Which data bound the garage ridge north end (J): the 2026 city aerial ridge line (roof-history `garage_ridge.json`, north end local (7.08, -0.58),
sd about 0.45 m across) and the 2019 surface cells on the ridge line (4.2 to 4.3 m up to y about -0.5, from the advisor review). Both put the
ridge end within about 1 m of the main ridge line; the fits put J 0.5 to 1 m short of it, as expected for a ridge 0.2 m lower.

Effect of one tape (first-order error propagation, NOT a refit; a tape cannot be added to the fit as a wing-length observation here because
the garage wing's north end is hidden under the main roof and does not change the visible valley):
- A tape on the visible garage ridge (gable end to the main roof) pins J to about 0.4 m (the outline at the gable end) and changes the west
  valley by about 1 ft (0.7 of the J error): it lowers the valley sigma from 3.5 ft to about 3.2 ft. Little.
- A tape across the garage (west eave to east eave) plus one from the main ridge to the south eave pins the valley's bottom end: sigma about 1.5 ft.
- Without any tape the sigma is 3.5 ft for this piece; the difference between the two lanes (7 ft) is about 2 sigma of that.
