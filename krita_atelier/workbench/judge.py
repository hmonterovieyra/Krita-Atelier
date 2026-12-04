"""The quality judge's pure part: one score (0 to 100) from a variant's measures, which the
plugin's ComfyUI node (comfyui_nodes/atelier_judge) takes against the original:

- identity: cosine similarity of the largest face's ArcFace embedding (InsightFace buffalo_l),
  original against variant; None when the original has no face or InsightFace is missing;
- seam: how much sharper the picture is along the edge of the edited region than the original
  was there (0 when the change blends in);
- drift: the mean change outside the region (0 when only the region changed).

With a face, identity weighs most; without one, seam and drift decide. Local only: the judge
leaves room for another backend later, it never calls one."""
WEIGHTS_FACE = {"identity": 0.6, "seam": 0.25, "drift": 0.15}
WEIGHTS_NO_FACE = {"seam": 0.6, "drift": 0.4}
IDENTITY_RANGE = (0.2, 0.7)  # ArcFace cosine: below is someone else, above is surely the same
SEAM_LIMIT = 0.08  # a seam this strong (mean extra gradient, 0..1 colour) scores nothing
DRIFT_LIMIT = 0.15  # a change outside the region this big scores nothing
KEYS = ("identity", "seam", "drift")


def _unit(value):
    return max(0.0, min(1.0, value))


def score(measures):
    """A variant's score, 0 to 100, from its {"identity", "seam", "drift"} measures."""
    if sorted(measures) != sorted(KEYS):
        raise ValueError(f"measures need {KEYS}, got {sorted(measures)}")
    seam, drift, identity = measures["seam"], measures["drift"], measures["identity"]
    if seam < 0 or drift < 0:
        raise ValueError(f"seam and drift cannot be negative, got {seam}, {drift}")
    parts = {"seam": 1 - _unit(seam / SEAM_LIMIT), "drift": 1 - _unit(drift / DRIFT_LIMIT)}
    weights = WEIGHTS_NO_FACE
    if identity is not None:
        low, high = IDENTITY_RANGE
        parts["identity"] = _unit((identity - low) / (high - low))
        weights = WEIGHTS_FACE
    return round(100 * sum(weights[k] * parts[k] for k in weights))


def rank(all_measures):
    """[(variant index, score)] best first; ties keep the variants' order."""
    scored = [(i, score(m)) for i, m in enumerate(all_measures)]
    return sorted(scored, key=lambda pair: -pair[1])
