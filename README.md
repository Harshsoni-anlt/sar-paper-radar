# SAR paper radar

New arXiv papers on synthetic aperture radar (SAR) and InSAR, one list a day. A GitHub Actions job writes it every
morning at 08:00 India time.

## Latest

<!-- latest:start -->
[2026-12-25](digests/2026/2026-12-25.md): 5 new papers.

- [SAR Pixel Transformation using Custom-Loss U-Net for Glacier Facies Segmentation](https://arxiv.org/abs/2612.41081)
- [Mamba-oil: A Compact State-Space Network with Physical Priors for Oil Spill Segmentation in SAR Imagery](https://arxiv.org/abs/2612.41051)
- [Repeat-pass interferometry for geosynchronous SAR: InSAR capability assessment of the LuTan-4 mission](https://arxiv.org/abs/2612.40593)
- [An Onboard Earth-Observation Processing Chain on a Dual-DPU CubeSat Module](https://arxiv.org/abs/2612.40572)
- [REGISTRAR: Multimodal Remote Sensing Image Registration in the Agentic Era](https://arxiv.org/abs/2612.40364)
<!-- latest:end -->

Every day's list is in [digests/](digests/), one Markdown file per day.

## What a digest holds

Each paper gets its title, linked to its arXiv page, and up to six authors. Then the date arXiv first published it
(UTC), its primary category and the first sentence of the abstract. All of that is arXiv's own text: nothing is summarised
or rewritten. A day with no new papers still gets a file, which says so and gives the query.

## The query

One request a day to arXiv's public API, newest submissions first:

```
(cat:eess.IV OR cat:cs.CV OR cat:physics.geo-ph OR cat:eess.SP) AND (ti:"synthetic aperture radar" OR abs:"synthetic aperture radar" OR ti:SAR OR abs:SAR OR ti:InSAR OR abs:InSAR OR ti:PolSAR OR abs:PolSAR OR ti:"Sentinel-1" OR abs:"Sentinel-1")
```

A paper is new if arXiv first published it in the last seven days and no earlier digest lists it. Seven days cover
weekends, when arXiv announces nothing, and the API's occasional lag.

## Run it yourself

Python 3.9 or later, standard library only, no key:

```
python3 radar.py              # writes today's file and the Latest section above
python3 radar.py --selftest   # no network: a saved arXiv response, a made-up day, an empty day
```

## How it runs

`.github/workflows/daily.yml` runs at 02:30 UTC, again at 12:30 UTC in case the morning run failed, and on demand.
It runs the self-test, then the script, and commits only when a file changed. Its token has one permission,
`contents: write`.

## Limits

- arXiv only. A paper that never reaches arXiv is never listed.
- Keyword match. "SAR" has other meanings, so an unrelated paper can slip in, and a radar paper that uses none of
  the terms is missed.
- The first sentence is not a summary. It is often background rather than the result.
- A paper can appear a day or more after its arXiv date, because the API lags the listing.
- If arXiv's API does not answer after three tries, the run fails and writes nothing. The evening run, or the next
  day's, picks up the papers it missed.

## Licence

Apache 2.0, see [LICENSE](LICENSE). Titles, author names and abstract sentences are quoted from arXiv's metadata and
belong to their authors; each entry links to its arXiv page.

Thank you to arXiv for use of its open access interoperability.
