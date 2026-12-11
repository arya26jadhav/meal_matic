"""
Proof documents an organization must keep on file, by organization type.

Kept free of router imports so both organization_documents.py (org portal) and
government_monitoring.py (govt portal) can use it without a circular import.
"""
from sqlalchemy import Column, Integer, String, DateTime, Date, Text, ForeignKey
from datetime import datetime

from database import Base


class OrganizationDocument(Base):
    """A proof document (FSSAI licence, registration certificate, ...) uploaded by an organization."""
    __tablename__ = "organization_document"

    document_id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(
        Integer, ForeignKey("organization.organization_id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    doc_type = Column(String(50), nullable=False)        # key from DOCUMENT_TYPES
    title = Column(String(255), nullable=False)
    document_number = Column(String(100), nullable=True)  # licence / registration / PAN number
    expiry_date = Column(Date, nullable=True)
    original_filename = Column(String(255), nullable=False)
    stored_path = Column(Text, nullable=False)
    file_ext = Column(String(10), nullable=False)         # pdf / jpg / jpeg / png
    file_size_bytes = Column(Integer, nullable=False)
    uploaded_at = Column(DateTime, nullable=False, default=datetime.utcnow)


# key -> (label, hint shown under the upload box)
DOCUMENT_TYPES = {
    "FSSAI_LICENSE": ("FSSAI Licence / Registration", "Food Safety licence (FSSAI card) for your kitchen or food business."),
    "REGISTRATION_CERT": ("Registration Certificate", "Society / trust / cooperative registration or incorporation certificate."),
    "TRUST_DEED": ("Trust Deed", "Registered trust deed."),
    "INCORPORATION_CERT": ("Certificate of Incorporation", "Issued by the Registrar of Companies (MCA)."),
    "PAN_CARD": ("PAN Card", "PAN of the organization."),
    "GST_CERT": ("GST Registration Certificate", "GST registration, if applicable."),
    "TAX_EXEMPTION_12A": ("12A / 80G Certificate", "Income-tax exemption certificate."),
    "FCRA_CERT": ("FCRA Registration", "Only if you receive foreign contributions."),
    "AUTHORIZATION_LETTER": ("Authorization Letter / Government Order", "Order or letter that authorizes the agency to run meal services."),
    "FIRE_SAFETY_NOC": ("Fire Safety NOC", "No-objection certificate for the kitchen premises."),
    "FOSTAC_CERT": ("FoSTaC Training Certificate", "Food safety supervisor training certificate."),
    "OTHER": ("Other Supporting Document", "Anything else that supports your application."),
}

# Fallback when organization_type is missing or not one of the known values.
_DEFAULT = (["FSSAI_LICENSE", "REGISTRATION_CERT", "PAN_CARD"],
            ["GST_CERT", "FIRE_SAFETY_NOC", "FOSTAC_CERT"])

# organization_type -> (required keys, optional keys). "OTHER" is always optional and appended.
REQUIREMENTS_BY_TYPE = {
    "NGO": (["FSSAI_LICENSE", "REGISTRATION_CERT", "PAN_CARD", "TAX_EXEMPTION_12A"],
            ["FCRA_CERT", "GST_CERT", "FIRE_SAFETY_NOC", "FOSTAC_CERT"]),
    "Trust / Foundation": (["FSSAI_LICENSE", "TRUST_DEED", "PAN_CARD", "TAX_EXEMPTION_12A"],
                           ["FCRA_CERT", "GST_CERT", "FIRE_SAFETY_NOC", "FOSTAC_CERT"]),
    "Cooperative / Self-help group": (["FSSAI_LICENSE", "REGISTRATION_CERT", "PAN_CARD"],
                                      ["GST_CERT", "FIRE_SAFETY_NOC", "FOSTAC_CERT"]),
    "Private company": (["FSSAI_LICENSE", "INCORPORATION_CERT", "PAN_CARD", "GST_CERT"],
                        ["FIRE_SAFETY_NOC", "FOSTAC_CERT"]),
    "Government agency": (["AUTHORIZATION_LETTER", "FSSAI_LICENSE"],
                          ["PAN_CARD", "FIRE_SAFETY_NOC", "FOSTAC_CERT"]),
    "Other": _DEFAULT,
}


def requirements_for(organization_type: str | None) -> list[dict]:
    """Ordered list of {doc_type, label, hint, required} for this organization type."""
    required, optional = REQUIREMENTS_BY_TYPE.get(organization_type or "", _DEFAULT)
    rows = [(k, True) for k in required] + [(k, False) for k in optional] + [("OTHER", False)]
    return [
        {"doc_type": k, "label": DOCUMENT_TYPES[k][0], "hint": DOCUMENT_TYPES[k][1], "required": req}
        for k, req in rows
    ]


def human_size(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.1f} MB"
    return f"{max(n / 1024, 0.1):.1f} KB"


def document_out(d: OrganizationDocument) -> dict:
    return {
        "id": d.document_id,
        "docType": d.doc_type,
        "typeLabel": DOCUMENT_TYPES.get(d.doc_type, (d.doc_type,))[0],
        "title": d.title,
        "documentNumber": d.document_number or "",
        "expiryDate": d.expiry_date.isoformat() if d.expiry_date else None,
        "fileName": d.original_filename,
        "ext": d.file_ext,
        "size": human_size(d.file_size_bytes),
        "uploadedAt": d.uploaded_at.isoformat() if d.uploaded_at else None,
    }


def completeness(organization_type: str | None, docs: list[OrganizationDocument]) -> dict:
    """How many of the required documents are on file."""
    required = [r["doc_type"] for r in requirements_for(organization_type) if r["required"]]
    have = {d.doc_type for d in docs}
    missing = [DOCUMENT_TYPES[k][0] for k in required if k not in have]
    uploaded = len(required) - len(missing)
    return {
        "required": len(required),
        "uploaded": uploaded,
        "missing": missing,
        "percent": int(round(100 * uploaded / len(required))) if required else 100,
    }
