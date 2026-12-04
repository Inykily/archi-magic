# Recipe: move Rhino textures to a project folder and repath (#292)

Use this recipe when the user asks to "repath Rhino textures", to collect the texture images of a `.3dm` into one folder, or when Rhino shows its temporary unpack folder as the texture path. Read `rhino-gotchas.md` first. Tested on Rhino 8 only.

## Pitfalls

1. **A normal save embeds the images again.** On open, Rhino unpacks the embedded copy and repoints the texture to its temporary folder. `FileWriteOptions.IncludeBitmapTable = False` did not help. Save with `-_SaveAs SaveTextures=No` instead.
2. **`open_doc` with `clearFirst` keeps materials.** It deletes objects only. A repath then also touches the previous file's materials and copies their images into the wrong folder.
3. **A new Rhino can open a crash-recovery file.** Then the document is not empty.
4. **Long repath calls hit the 300 second timeout.** The script keeps running, Rhino can crash, and all work in memory is lost.
5. **`GetTextures()` shows only the legacy texture table.** After a repath of the material texture slots, `GetTextures()` showed the new folder for every texture. The saved file still held the old unpack paths in the render-material data (about 4 hits for each texture in a byte search). On a computer without the old unpack folder, the textures show black or missing. Set the path on the render-material children too (step 5).
6. **A worksession merges textures by file name.** When several models are attached together in a worksession, a material can show another model's image with the same file name (for example `Unnamed-N.png`), even when each model has its own folder. Give every image a name that is unique across the models (step 4).
7. **A weak check can pass on a wrong file.** Two checks passed while the file was still wrong: the `GetTextures()` paths and a plain "0 embedded files" count. Use the full check in steps 7 and 8.

## Steps

1. Use one new, empty Rhino session for each model file. If you start it with `spawn_slot`, record its pid in a file and find the slot by its pid later (see "Slots" in `rhino-gotchas.md`). Before `open_doc`, check that `doc.Objects.Count` and `doc.Materials.Count` are both 0. Do not rely on `clearFirst`. If the document is not empty, ask the user to start a new empty model.
2. Use one texture folder for each model file, for example `<project textures>\<model name>\`.
3. List the current texture paths: run `rhino_texture_check.py` (am-rhino-model-health) with `INPUTS = {"folder": "<new folder>", "max_items": 10000}`. Every current path is in `outside_folder`. Stop if `name_clashes` is not empty, and ask the user.
4. Copy the files outside Rhino, with PowerShell, in small batches. Give each copy a model prefix: `<model>_<image name>`, for example `model-a_Unnamed-3.png`. Then the names are unique across the models of one worksession. Check each copy by hash (`Get-FileHash -Algorithm MD5` on the source and the copy). When a file with the same name exists in the target, compare the hashes. Same hash: keep it. Different hash: stop and ask. Write each copied file and its hash to a progress file, so a rerun skips it.
5. Change the texture paths in Rhino in batches of less than about 2 minutes each. Write progress to a file (see "After a timeout" in `rhino-gotchas.md`). For each render material, walk its child contents and set `Filename` on each texture child, inside `BeginChange` and `EndChange`. In the field session this also updated the legacy texture table. Pattern (not verified live in this form; `new_path` is your own function that maps an old path to the new prefixed file):

```python
import Rhino
doc = __rhino_doc__
RC = Rhino.Render.RenderContent

def walk(content):
    child = content.FirstChild
    while child is not None:
        yield child
        for grandchild in walk(child):
            yield grandchild
        child = child.NextSibling

changed = 0
for rm in doc.RenderMaterials:
    for child in walk(rm):
        old = getattr(child, "Filename", None)
        if not old:
            continue
        new = new_path(old)
        if new and new != old:
            child.BeginChange(RC.ChangeContexts.Program)
            child.Filename = new
            child.EndChange()
            changed += 1
print("AM_RESULT " + repr({"changed": changed}))
```

6. Save a NEW file next to the original with `run_command`: `-_SaveAs SaveTextures=No "<full path of the new file>"`. Never overwrite the original file. A combined file that embeds copies of the images can override the models in a worksession. Save it the same way.
7. Check each saved file: run `rhino_texture_check.py` with `INPUTS = {"path": "<new file>", "folder": "<new folder>", "stale_text": ["<old folder name>"]}`. `ok` must be true: 0 paths outside the folder, 0 missing files, 0 embedded files, and 0 hits of `UnpackedFiles` and of the old folder names in the file bytes (ASCII and UTF-16). `embedded_files` is `null` when this Rhino cannot count them; then say so.
8. For models that are used together, run the check once with `INPUTS = {"paths": [<all new files>]}`. `shared_names` must be empty. Then attach all the models in a new Rhino and check that each texture path points to its own model folder. Ask the user to open the real worksession and confirm that the wrong or black patches are gone.
9. Report the counts for each file.

Not verified: whether `SaveTextures=No` works the same in Rhino 9. The byte search, the `paths` check and the render-material pattern above were not run live in this form.
