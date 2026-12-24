# Essentia Pre-trained Models

## License

All models in this directory are licensed under the **Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International License (CC BY-NC-SA 4.0)**.

**Copyright © Music Technology Group, Universitat Pompeu Fabra**

### License Terms

You are free to:

- **Share** — copy and redistribute the models in any medium or format
- **Adapt** — remix, transform, and build upon the models

Under the following terms:

- **Attribution** — You must give appropriate credit to Music Technology Group, Universitat Pompeu Fabra, provide a link to the license, and indicate if changes were made.
- **NonCommercial** — You may not use the models for commercial purposes.
- **ShareAlike** — If you remix, transform, or build upon the models, you must distribute your contributions under the same CC BY-NC-SA 4.0 license.

### Full License

<https://creativecommons.org/licenses/by-nc-sa/4.0/>

### Commercial Licensing

For commercial licensing of these models, please contact:

- Music Technology Group
- Universitat Pompeu Fabra
- Barcelona, Spain
- <https://www.upf.edu/web/mtg/contact>

## Source

These models are from the Essentia project:

- Homepage: <https://essentia.upf.edu/>
- Models: <https://essentia.upf.edu/models.html>
- GitHub: <https://github.com/MTG/essentia>

## Using these files

The `.onnx` files are committed to this repository; there is no download step. The `dockerfile` copies this directory to `/app/models` in the image (`NOMARR_MODELS`).

## Citation

If you use these models in your research, please cite:

```bibtex
@inproceedings{alonso2020tensorflow,
  title={Tensorflow Audio Models in {Essentia}},
  author={Alonso-Jim{\'e}nez, Pablo and Bogdanov, Dmitry and Pons, Jordi and Serra, Xavier},
  booktitle={International Conference on Acoustics, Speech and Signal Processing ({ICASSP})},
  year={2020}
}
```

## Modified models shipped with Nomarr

The licence's **Attribution** term asks that changes be indicated, and its **ShareAlike**
term covers adaptations. The two fused graphs below are adaptations of the Essentia models
in this directory. They are licensed **CC BY-NC-SA 4.0**, like the originals, and remain
for non-commercial use only.

| File | Built from | Changes |
| --- | --- | --- |
| `effnet/pipeline/pipeline-*.onnx` | `discogs-effnet-bsdynamic-1` and its 3 heads | backbone and heads fused into one ONNX graph (opset 13); log-mel spectrogram, patch cutting and per-patch loudness computed inside the graph |
| `musicnn/pipeline/pipeline-*.onnx` | `msd-musicnn-1` and its 8 heads | as effnet, plus: the two one-channel time convolutions rewritten as an equivalent matrix product; backbone weights and arithmetic in float16 |

Each graph's `pipeline.json` lists the SHA-256 of every model it was built from and has a
`license` block with the licence, the attribution and these changes. The same entries are
in the graph's own ONNX metadata (`license`, `license_url`, `attribution`, `modified`,
`changes`), so they travel with the file. Both are written by
`scripts/tools/build_pipeline_models.py`.

The graphs are derived, so they are not committed: the image build's `pipelines` stage
(`dockerfile`) makes them from the models in this directory and ships them in `/app/models`.
In a checkout, run the script (see its docstring) to make them.

`frontend/log-mel-*.onnx` is Nomarr's own log-mel spectrogram (`scripts/tools/build_mel_frontend.py`).
It contains no Essentia model weights. It is part of Nomarr, which is licensed AGPL-3.0-or-later.

## Model Descriptions

See `docs/upstream/modelsinfo.md` for detailed information about each model.

## Directory Structure

```
models/
├── effnet/
│   ├── embeddings/     # discogs-effnet backbone (.onnx)
│   ├── heads/softmax/  # classification heads (.onnx)
│   └── pipeline/       # fused graph (adaptation, see above) + pipeline.json; built, not committed
├── musicnn/
│   ├── embeddings/     # msd-musicnn backbone (.onnx)
│   ├── heads/softmax/
│   └── pipeline/
├── frontend/           # Nomarr's GPU log-mel spectrogram (.onnx)
└── README.md           # This file
```

The app uses a backbone's fused graph on the GPU while every model it was built from is
installed unchanged; otherwise, and on the CPU, it runs the separate models.

## Text search model (vibe-embed)

`build_resources/models/vibe/` is **not** committed and is **not** Essentia. It holds the model
text search uses, [vibe-embed v1.2](https://huggingface.co/Divi19/vibe-embed): an audio encoder
(EfficientAT mn20, 32 kHz, 10 s windows) and a text encoder (Qwen3-Embedding-0.6B, 8-bit weights,
CPU) that put songs and descriptions in one 512-number space.

| | |
| --- | --- |
| Licence | Apache-2.0 for the model files; EfficientAT code MIT; Qwen3-Embedding-0.6B Apache-2.0. Not the Essentia licence above: no non-commercial term applies to these files |
| Training music | CC0, CC BY and public-domain songs (Jamendo, Free Music Archive); the credit list is `vibe/CREDITS.csv` |
| Changes by Nomarr | `audio_encoder.onnx`: the STFT step is rewritten as an equivalent convolution, so that it runs on the GPU (`scripts/tools/build_vibe_graph.py`); the weights and all other files are as published |
| Size | about 0.9 GB (text encoder 815 MB, audio encoder 72 MB) |
| Fetched by | `scripts/tools/fetch_vibe_model.py <models-dir>`, from one pinned revision with a SHA-256 for every file; the dockerfile's `vibe-model` stage runs it. It ends by writing `vibe/manifest.json` (revision and each file's hash); the model's version tag is a hash of that manifest and `config.json`, and a folder without the manifest counts as not installed |

Without the folder, text search is off and nothing else changes. The folder is left out of the
model suite hash (`compute_model_suite_hash`), so installing it never queues a re-analysis.
