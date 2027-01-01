# Looks

The 15 looks in Asclepius. `python looks/make_luts.py looks/luts` generates the `.cube` files from the parameters in the script (it needs
`numpy`), and `looks_parameters.json` records them. The camera tables in `../patch/looks_default.json` were fitted from these
files with `tools/fit_default_looks.py`, using colours measured on the camera (`measured/epl8_patches.npz`):

```
python tools/fit_default_looks.py "<stock firmware file>"
```

**Licence:** the looks are [CC BY-NC-SA 4.0](../../LICENSE-LOOKS). The script `make_luts.py` and the measured colours in `measured/` are
[GPL-3.0](../../LICENSE), as the rest of the code.
