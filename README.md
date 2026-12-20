# 3D print renders

Renders of my finished 3D print models. My iPhone Home Screen widget ("Latest Print") reads `index.json` about once an hour and shows these renders, newest first.

## Layout

- `index.json` lists the prints, newest first. The widget shows the first one as the latest print.
- `<id>/<side>.png` holds one transparent render per side (`front`, `right`, `back`, `left`), rendered from the print's STL files.
- `tools/render_stl.py` makes those renders from STL files.

## Adding a print

1. Render it: `python3 tools/render_stl.py <id> part1.stl part2.stl@dx,dy,dz#RRGGBB ...` (needs numpy and Pillow). It prints the ratio and size to use below.
2. Add an entry at the top of `prints` in `index.json`:

```json
{
  "id": "lightning-staff",
  "name": "Lightning staff",
  "finished": "2026-12-20",
  "note": "One short line on the latest change",
  "ratio": 0.37,
  "sides": ["front", "right", "back", "left"],
  "facts": [["Height", "1630 mm"], ["Parts", "8"], ["Mesh", "2.1M triangles"]]
}
```

`id` is lowercase letters, digits and dashes, and matches the folder name. `ratio` is width / height of the renders. `facts` holds up to 4 pairs, each value at most 18 characters. To re-render a print, keep its `id` and set `"v"` to a new value (for example the date) so phones fetch the new images.

3. Commit and push to `main`. The widget picks it up at its next refresh, or right away with its refresh button.

## Prints

| Print | Front | Right | Back | Left |
|---|---|---|---|---|
| Morel lamp (Dec 13) | ![](morel-lamp/front.png) | ![](morel-lamp/right.png) | ![](morel-lamp/back.png) | ![](morel-lamp/left.png) |

Morel lamp: assembled height 300 mm, cap 113 × 105 × 190 mm, stem 104 × 104 × 116 mm, 1.7M triangles. Rendered with
`python3 tools/render_stl.py morel-lamp "morel_lamp_cap.stl@2.546,-1.474,110#DBB380" "morel_lamp_stem_base.stl#EDE6D6" --cavity`.
