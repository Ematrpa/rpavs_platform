"""
Screenshots on Platform Feedback (FB-2026-00003).

Submitters have create and if-owner read on Platform Feedback, but not write, so
Frappe's upload_file refuses to attach a file to their record. The platform instead
calls upload_file with `method=rpavs_platform.api.feedback.attach_image` and the
`feedback` name: upload_file reads the file (and, for website users, only accepts
its allowed types) and hands it to this method, which attaches it on the
submitter's behalf. Only images, only to the caller's own feedback, only while it
is still New, and at most MAX_ATTACHMENTS per record.
"""

import io
import mimetypes

import frappe
from frappe import _

MAX_ATTACHMENTS = 5
MAX_BYTES = 5 * 1024 * 1024
# Website users may upload PNG, JPEG and GIF (frappe.handler.ALLOWED_MIMETYPES).
IMAGE_FORMATS = {"PNG": "image/png", "JPEG": "image/jpeg", "GIF": "image/gif"}


@frappe.whitelist(methods=["POST"])
def attach_image():
    name = frappe.form_dict.get("feedback")
    content = getattr(frappe.local, "uploaded_file", None)
    filename = getattr(frappe.local, "uploaded_filename", None)
    if not name or not content or not filename:
        frappe.throw(_("Choose an image to attach."))

    doc = frappe.get_doc("Platform Feedback", name)
    if doc.submitted_by != frappe.session.user:
        frappe.throw(_("You can only attach images to your own feedback."), frappe.PermissionError)
    if doc.status != "New":
        frappe.throw(_("Images can only be added while the feedback is New."))

    validate_image(content, filename)

    if (
        frappe.db.count("File", {"attached_to_doctype": doc.doctype, "attached_to_name": doc.name})
        >= MAX_ATTACHMENTS
    ):
        frappe.throw(_("You can attach up to {0} images.").format(MAX_ATTACHMENTS))

    file = frappe.get_doc(
        {
            "doctype": "File",
            "attached_to_doctype": doc.doctype,
            "attached_to_name": doc.name,
            "file_name": filename,
            "content": content,
            "is_private": 1,
        }
    ).insert(ignore_permissions=True)
    return {"name": file.name, "file_name": file.file_name, "file_url": file.file_url}


def validate_image(content, filename):
    """The bytes must be a real PNG, JPEG or GIF matching the file name, within MAX_BYTES."""
    from PIL import Image

    if len(content) > MAX_BYTES:
        frappe.throw(_("Each image must be {0} MB or smaller.").format(MAX_BYTES // (1024 * 1024)))

    try:
        with Image.open(io.BytesIO(content)) as image:
            image_format = image.format
            image.verify()
    except Exception:
        image_format = None

    if image_format not in IMAGE_FORMATS or mimetypes.guess_type(filename)[0] != IMAGE_FORMATS[image_format]:
        frappe.throw(_("Only PNG, JPG or GIF images can be attached."))
