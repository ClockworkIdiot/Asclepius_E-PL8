# Build sources

None of these are needed to build the firmware file: the builder reads `patch/caves_epl8.json`. These scripts are the source
of that file.

`build_caves.py` regenerates it from the other scripts here, and reports whether the result is identical:

```
EPL8_STOCK="<stock firmware file>" python tools/build_caves.py
```

`fit_default_looks.py` fits the 15 looks and needs `numpy`.
