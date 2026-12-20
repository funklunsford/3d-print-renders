# 3D print renders

Renders of my finished 3D print models. My iPhone Home Screen widget ("Latest Print") reads `index.json` about once an hour and shows these renders, newest first.

## Layout

- `index.json` lists the prints, newest first. The widget shows the first one as the latest print.
- `<id>/<side>.png` holds one transparent render per side (`front`, `right`, `back`, `left`), rendered from the print's STL files.
- `tools/render_stl.py` makes those renders from STL or 3MF files.

## Adding a print

1. Render it: `python3 tools/render_stl.py <id> part1.stl part2.stl@dx,dy,dz#RRGGBB ...` (needs numpy, scipy and Pillow). It takes `.3mf` plates too (`plate.3mf:object name` for one object), and `#RRGGBB/RRGGBB` gives grooves an inlay color such as resin. It prints the ratio and size to use below.
2. Add an entry to `prints` in `index.json`, keeping the list newest first:

```json
{
  "id": "my-print",
  "name": "My print",
  "finished": "2026-12-20",
  "note": "One short line on the latest change",
  "ratio": 0.37,
  "sides": ["front", "right", "back", "left"],
  "facts": [["Height", "200 mm"], ["Parts", "2"], ["Mesh", "1.2M triangles"]]
}
```

`id` is lowercase letters, digits and dashes, and matches the folder name. `ratio` is width / height of the renders. `facts` holds up to 4 pairs, each value at most 18 characters. To re-render a print, keep its `id` and set `"v"` to a new value (for example the date) so phones fetch the new images.

3. Commit and push to `main`. The widget picks it up at its next refresh, or right away with its refresh button.

## Prints

| Print | Front | Right | Back | Left |
|---|---|---|---|---|
| Morel lamp (Dec 13) | ![](morel-lamp/front.png) | ![](morel-lamp/right.png) | ![](morel-lamp/back.png) | ![](morel-lamp/left.png) |
| Lightning staff (Nov 28) | ![](lightning-staff/front.png) | ![](lightning-staff/right.png) | ![](lightning-staff/back.png) | ![](lightning-staff/left.png) |

Morel lamp: assembled height 300 mm, cap 113 × 105 × 190 mm, stem 104 × 104 × 116 mm, 1.7M triangles. Rendered with
`python3 tools/render_stl.py morel-lamp "morel_lamp_cap.stl@2.546,-1.474,110#DBB380" "morel_lamp_stem_base.stl#EDE6D6" --cavity`.

Lightning staff (v3): assembled height 1627 mm from 8 parts on 4 plates, 6.9M triangles, wood #C98E5C with cyan resin #8FF3FF in the grooves of parts 4 to 7. The plates hold the parts where they print, so each part was moved onto the one below it: its bottom outline matched to the outline just under that part's 25 mm joint. Rendered with
`python3 tools/render_stl.py lightning-staff "plate1_parts_0-3.3mf:0_butt_cap#C98E5C" "plate1_parts_0-3.3mf:1_shaft@101.74,112.74,47.39#C98E5C" "plate1_parts_0-3.3mf:2_shaft@3.13,113.79,269.27#C98E5C" "plate1_parts_0-3.3mf:3_shaft@59.83,19.68,491.16#C98E5C" "plate2_parts_4-5.3mf:4_shaft@21.53,108.15,713.05#C98E5C/8FF3FF" "plate2_parts_4-5.3mf:5_shaft@-102.38,94.03,934.93#C98E5C/8FF3FF" "plate3_part_6.3mf:6_shaft@-0.55,112.16,1156.82#C98E5C/8FF3FF" "plate4_part_7_hook.3mf:7_hook_top@13.77,106.46,1378.71#C98E5C/8FF3FF" --cavity`.
