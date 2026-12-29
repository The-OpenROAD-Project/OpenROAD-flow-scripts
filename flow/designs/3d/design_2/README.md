# design_2

Four `Compute_Large` chiplets side by side on an organic substrate. It is
design 2 of *An open-source benchmark suite of 3D-IC testcases*, one of the
suite's foundational 2.5D configurations, and the example design of the
[3D hybrid bonding yield flow](../../../../docs/user/ThreeDFlow.md).

## Source

The design files are from `3Dblox_Designs/design_2` in `3Dblox_Designs.zip`
of the dataset below, as published on 2026-09-03, and are not modified. One
file of that directory is left out: `unsupported_features.txt`, which serves
the dataset's converter back to the CATCH format and which nothing here reads.

> Jooyeon Jeong, Rohan Soni, Anthony Foo, Richard Chen, Alexander Graening,
> Cho Moon, Dooseok Yoon, Osama Hammad, Andrew Kahng, Puneet Gupta (2026).
> *Data from: An open-source benchmark suite of 3D-IC testcases.* Dryad.
> <https://doi.org/10.5061/dryad.76hdr7tb6>

SHA-256 of `3Dblox_Designs.zip`:
`d2dc58f4e543798ae382f5bc7cebe84752875ecf74b8ab3c1605a32c3dfc681d`

## License

| Files | License |
| --- | --- |
| The design files from the dataset | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/), the license Dryad publishes the dataset under |
| `design_2.yaml` | Apache License 2.0, Copyright 2025 UCLA NanoCAD Laboratory; see [LICENSE.YAP](./LICENSE.YAP). It is a copy of `D2W/configs/GOLDEN.yaml` from [YAP](https://github.com/nanocad-lab/YAP) |
| `config.mk`, `README.md` | The license of this repository |

## Citation

The authors of the dataset ask that work using these designs cite both the
dataset, as given under Source, and the paper that describes it:

> Rohan Soni, Jooyeon Jeong, Alexander Graening, Anthony Foo, Richard Chen,
> Puneet Gupta (2026). *An Open-Source Benchmark Suite of 3D-IC Testcases.*
> arXiv preprint. <https://doi.org/10.48550/arXiv.2608.25155>

## Files

| File | From | Read by |
| --- | --- | --- |
| `generated_stack_config.3dbx` | Dataset | OpenROAD, YAP |
| `generated_chiplet_definitions.3dbv` | Dataset | OpenROAD, YAP |
| `Compute_Large_<n>_From_Substrate_Organic.bmap` | Dataset | OpenROAD, YAP |
| `Substrate_Organic_To_Compute_Large_<n>.bmap` | Dataset | OpenROAD |
| `lef_file.lef` | Dataset | OpenROAD |
| `Compute_Large_<n>.3dbf`, `Substrate_Organic.3dbf` | Dataset | YAP |
| `bump_connectivity.v` | Dataset | Not read by the flow. A Verilog netlist of which bumps share a net |
| `design_2.yaml` | YAP | YAP: the simulation parameters |
| `config.mk` | This repository | `make`: the design configuration |
