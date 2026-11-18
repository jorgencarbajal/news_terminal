# Kepler (home server) – Hardware Reference

Collected 2026-11-11 for the local LLM / GPU plan.

## System
| Item | Value |
|---|---|
| Model | HP Compaq Elite 8300 SFF (small form factor) |
| Motherboard | HP 3397 (Intel Q77 chipset) |
| CPU | Intel Core i5-3470, 4 cores / 4 threads, 3.2 GHz (Ivy Bridge, 2012). Has AVX, no AVX2 |
| RAM | 8 GB DDR3-1600 (2 x 4 GB in DIMM1 and DIMM3). 4 slots, max 32 GB. Non-ECC |
| Storage | HP SSD S750 256 GB, ~203 GB free |
| Graphics | Intel integrated only. No GPU installed |
| OS | Ubuntu 26.04.1 LTS, kernel 7.0.0-42-generic |

## Expansion slots (all low-profile, all empty)
| Slot | Notes |
|---|---|
| X16PCIEXP | Main GPU slot. dmidecode says PCIe 2.0, but with this CPU it should run at PCIe 3.0 x16. Verify with the command below |
| X4PCIEXP | Full-length slot, but only 4 lanes wired. PCIe 2.0 x4 |
| X1PCIEXP1 | PCIe 2.0 x1 |
| PCI1 | Old PCI. Not useful for GPUs |

Check real speed of the main slot (8GT/s = PCIe 3.0, 5GT/s = PCIe 2.0):
```bash
sudo lspci -vv -s 00:01.0 | grep -E "LnkCap|LnkSta"
```

## Limits for adding GPUs
1. **Power supply**: stock HP SFF PSU is about 240 W with an HP-specific connector and no PCIe power cables (confirm on the PSU label). Any GPU inside the case must run on slot power alone (75 W max).
2. **Case size**: SFF case only takes low-profile (half-height) cards.
3. **Second slot is x4**: fine for running a model split across two GPUs (llama.cpp layer split), just slower to load.
4. **RAM**: 8 GB is low. Upgrading to 32 GB (4 x 8 GB DDR3-1600 non-ECC) is cheap and helps with loading models.
5. **CPU**: old and no AVX2, so running any part of a model on the CPU will be slow. Plan for the model to fit fully in GPU memory.
6. **Old BIOS**: may not support "Above 4G decoding". Consumer GPUs are fine; some older datacenter cards (e.g. Tesla P40) need it and may not boot.

## Options
- **A. GPUs inside the case**: low-profile cards that draw 75 W or less (e.g. RTX A2000 12 GB, RTX 2000 Ada 16 GB, RTX 4000 SFF Ada 20 GB, Tesla T4 16 GB). Tesla cards have no fans and need extra airflow. Two double-width cards may not fit.
- **B. GPUs outside the case**: riser cables from the x16 and x4 slots to an open frame, powered by a separate ATX PSU (use a dual-PSU sync adapter so both turn on together). Allows full-size cards like used RTX 3090 (24 GB each).
- **C. Different base machine**: a used workstation (e.g. HP Z440 / Z640, Dell Precision T5810 / T7810) has a real PSU with PCIe power and multiple x16 slots.

## Rough GPU memory needed (4-bit quantized models)
| Model size | VRAM needed |
|---|---|
| 7–8B | ~6 GB |
| 14B | ~10 GB |
| 32B | ~20–22 GB |
| 70B | ~40–48 GB |

Add a few GB on top for longer context.
