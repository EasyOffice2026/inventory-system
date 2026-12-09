from sqlalchemy.orm import Session

from app.models import Category, Company

DEFAULT_CATEGORIES = [
    ("stone", "Crystals", "كريستال", "CRY"), ("stone", "Pearls", "لؤلؤ", "PRL"),
    ("stone", "Sequins", "ترتر", "SEQ"), ("stone", "Beads", "خرز", "BED"),
    ("stone", "Rhinestones", "أحجار لامعة", "RHS"),
    ("fabric", "Chiffon", "شيفون", "CHF"), ("fabric", "Silk", "حرير", "SLK"),
    ("fabric", "Satin", "ساتان", "SAT"), ("fabric", "Tulle", "تول", "TUL"),
    ("fabric", "Lace", "دانتيل", "LAC"), ("fabric", "Crepe", "كريب", "CRP"),
]


def new_company(db: Session, name: str, name_ar: str | None = None, hrm_brand_id: int | None = None) -> Company:
    company = Company(name=name, name_ar=name_ar, hrm_brand_id=hrm_brand_id)
    db.add(company)
    db.flush()
    for t, cname, cname_ar, prefix in DEFAULT_CATEGORIES:
        db.add(Category(company_id=company.id, type=t, name=cname, name_ar=cname_ar, code_prefix=prefix))
    return company
