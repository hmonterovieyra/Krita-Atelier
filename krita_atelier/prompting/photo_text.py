"""Back to photo with SDXL: the prompt that repaints the canvas as a real camera photograph
(pure Python, stdlib only). FLUX.2 Klein's instruction is klein_text.photo_instruction."""

PHOTO_POSITIVE = ("RAW photograph taken with a camera, real photo, natural light, realistic "
                  "shadows and reflections, consistent lighting across the scene, true-to-life "
                  "colours, fine natural detail and texture, subtle film grain, sharp focus")
PHOTO_NEGATIVE = ("painting, drawing, illustration, cartoon, anime, sketch, render, cgi, 3d, "
                  "digital art, airbrushed, plastic skin, pasted, collage, cutout, flat lighting, "
                  "oversaturated, watermark, text")


def photo_prompt(description=""):
    """(positive, negative) for SDXL; the user's description of the picture leads."""
    text = " ".join(str(description or "").split())
    positive = f"{text}, {PHOTO_POSITIVE}" if text else PHOTO_POSITIVE
    return positive, PHOTO_NEGATIVE
