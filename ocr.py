"""Local PP-OCRv4 English recognition for explicitly selected, single-line regions."""

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort


@lru_cache(maxsize=1)
def model():
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
    net = ort.InferenceSession(
        str(Path(__file__).parent / "vendor/rapidocr/en.onnx"),
        sess_options=opts,
        providers=["CPUExecutionProvider"],
    )
    charset = (
        [""] + net.get_modelmeta().custom_metadata_map["character"].split("\n") + [" "]
    )
    return net, charset


def recognize(rgb):
    net, chars = model()
    h, w = rgb.shape[:2]
    width = min(640, round(w * 48 / h))
    pixels = cv2.resize(rgb[:, :, ::-1], (width, 48), interpolation=cv2.INTER_CUBIC)
    tensor = np.zeros((1, 3, 48, max(160, width)), dtype=np.float32)
    tensor[0, :, :, :width] = pixels.transpose(2, 0, 1) / 127.5 - 1
    pred = net.run(None, {net.get_inputs()[0].name: tensor})[0][0]
    prev = 0
    pieces = []
    scores = []
    for i, k in enumerate(pred.argmax(axis=-1)):
        if k and k != prev:
            pieces.append(chars[k])
            scores.append(pred[i, k])
        prev = k
    return "".join(pieces).strip(), float(np.mean(scores)) if scores else 0
