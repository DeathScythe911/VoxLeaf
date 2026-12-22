# Third-party components and distribution

VoxLeaf installs dependencies and explicitly downloads model weights; this ZIP
does not bundle the weights, third-party wheels or private books.

- Kokoro ONNX runtime wrapper: MIT, copyright thewh1teagle. Preserve its license
  notice when redistributing its software.
  https://github.com/thewh1teagle/kokoro-onnx/blob/main/LICENSE
- Kokoro-82M model: upstream model card declares Apache-2.0. Check the model card
  and voice asset notices for your selected release/languages before redistribution.
  https://huggingface.co/hexgrad/Kokoro-82M
- faster-whisper: MIT, copyright SYSTRAN.
  https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE
- PyMuPDF/MuPDF: AGPL or commercial licensing. This dependency was already used
  by the supplied app. Public service/distribution must comply with the chosen
  license. Do not assume that giving someone this ZIP alone addresses every
  corresponding-source obligation; review the actual license and provide required
  source access, or obtain a commercial license / replace the PDF backend.
  https://pymupdf.readthedocs.io/en/latest/about.html
  https://pymupdf.io/licensing
- FFmpeg/PyAV, espeak-ng/phonemizer, ONNX Runtime, CTranslate2 and other transitive
  packages have their own notices. Keep notices from installed distributions and
  container packages. Native-library licenses depend on the actual build.

The app owner has not selected an overall public source-code license in the
supplied project. No ownership or licensing choice has been made on their behalf.
