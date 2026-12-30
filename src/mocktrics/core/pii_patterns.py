"""Vietnamese and English CV patterns adapted from nhom-42 UC-01."""

import re

VIETNAMESE_D = str.maketrans("đĐ", "dD")

# Labels are matched against an accent-folded view with the same character offsets.
LABELS = {
    "full_name": r"ho(?: va| &)? ten|ten(?: ung vien)?|ung vien|(?:full |candidate )?name|candidate",
    "gender": r"gioi tinh|gender|sex",
    "date_of_birth": r"ngay sinh|sinh ngay|nam sinh|sinh nam|d\.?o\.?b\.?|date of birth|birth (?:date|day|year)|birthday|year of birth",
    "age_or_dob": r"tuoi|age",
    "hometown": r"que(?: quan)?|nguyen quan|noi sinh|home ?town|birthplace|place of birth|originally from",
    "ethnicity": r"dan toc|sac toc|ethnic(?:ity| group| background)|race",
    "religion": r"ton giao|tin nguong|religion|faith|religious affiliation",
    "marital_status": r"(?:tinh trang )?hon nhan|tinh trang gia dinh|marital status",
    "appearance": r"ngoai hinh|dac diem nhan dang|chieu cao|can nang|mau (?:mat|toc)|(?:physical )?appearance|height|weight|build|(?:eye|hair) colo[u]r|distinguishing marks",
    "portrait": r"anh(?: chan dung| the| ca nhan| ho so)?|(?:profile|headshot|portrait|candidate) (?:photo|image|picture)|photo(?:graph)?|headshot|portrait",
    "phone": r"dien thoai|so (?:dien thoai|dt|lien he)|sdt|dt|dtd[d]?|phone(?: number)?|mobile(?: number)?|tel(?:ephone)?|hotline|zalo",
    "address": r"dia chi(?: hien tai| thuong tru| lien he| tam tru)?|noi (?:o(?: hien tai)?|cu tru)|ho khau(?: thuong tru)?|(?:(?:home|postal|mailing|residential|current|permanent|street) )?address|residence",
    "email": r"e-?mail(?: address)?|thu dien tu",
    "identity_number": r"(?:so )?(?:cccd|cmnd|can cuoc(?: cong dan)?|ho chieu)|passport(?: number)?|ssn|national id",
    "secret": r"api[ _-]?key|access token|mat khau|password",
}
_LABEL = "|".join(f"(?P<{kind}>{aliases})" for kind, aliases in LABELS.items())
_NEXT_LABEL = "|".join(f"(?:{aliases})" for aliases in LABELS.values())
_SEPARATOR = r" *[:：=–—-] *"
LABELED_FIELD = re.compile(
    rf"(?:^|(?<=[|;•,])) *[•*\-]? *(?P<field>(?:{_LABEL}){_SEPARATOR}"
    rf"(?:\n(?! *(?:{_NEXT_LABEL}){_SEPARATOR}) *)?(?P<value>[^\n|;•]+?))"
    rf"(?= *(?:$|[|;•]|, *(?:{_NEXT_LABEL}){_SEPARATOR}))",
    re.IGNORECASE | re.MULTILINE,
)
_PATTERNS = (
    (
        "email",
        r"(?<![\w.+-])[\w.+-]+ *(?:@|\[at\]|\(at\)) *[\w-]+(?: *(?:\.|\[dot\]|\(dot\)) *[\w-]+)+",
    ),
    (
        "phone",
        (
            r"(?<!\w)(?:\+\d{1,3}[ ().-]*(?:\d[ ().-]*){7,12}\d"
            r"|(?:\+?84[ .-]?\(?0?\)?|0)[ .-]?[1-9](?:[ .-]?\d){8,9}"
            r"|(?:\(\d{3}\) *|\d{3}[-. ])\d{3}[-. ]\d{4})(?!\w)"
        ),
    ),
    (
        "identity_number",
        r"\b(?:cccd|cmnd|căn cước(?: công dân)?|passport|ssn|national id) +[A-Z0-9][A-Z0-9 .-]{4,18}\b",
    ),
    (
        "social_url",
        r"\b(?:https?://|www\.|(?:linkedin|github|facebook)\.com/)[^\s<>|;]+",
    ),
    (
        "portrait",
        r"!\[[^\]\n]*\]\([^\n)]*\)|data:image/[\w.+-]+;base64,[A-Za-z0-9+/=]+",
    ),
    ("secret", r"\b(?:sk-(?:proj-)?|gh[pousr]_|github_pat_)[A-Za-z0-9_-]{12,}\b"),
)
_CONTEXT_PATTERNS = (
    (
        "religion",
        r"\b(?:i (?:practi[cs]e|follow)|my religion is) +(?:buddhism|christianity|islam|hinduism|judaism|catholicism)\b",
    ),
    (
        "ethnicity",
        r"\bi identify (?:with|as) +[^\n.;|]+? +(?:ethnicity|ethnic group)\b",
    ),
    (
        "hometown",
        r"\bi grew up in +[^\n,.;|]+",
    ),
    (
        "date_of_birth",
        r"\b(?:sinh (?:ngay|nam|vao)|ngay sinh|dob|date of birth|born (?:on|in)) *[:\-]? *(?:(?:\d{1,2}[/.-]){2}\d{2,4}|(?:19|20)\d{2}(?:-\d{2}-\d{2})?|\d{1,2} (?:thang \d{1,2}(?: nam)?|[a-z]{3,9}) \d{4})\b",
    ),
    ("age_or_dob", r"\b\d{1,3}(?: +tuoi|[- ]years?[- ]old| +y/o)\b"),
    (
        "gender",
        (
            r"\b(?:(?:gioi tinh|gender|sex) +(?:nam|nu|male|female|non[- ]binary|khac)"
            r"|toi la (?:nam gioi|nu gioi|nu)|(?:i am|i'm) (?:a )?(?:woman|man|female|male|non[- ]binary))\b"
        ),
    ),
    (
        "marital_status",
        (
            r"\b(?:doc than|(?:da )?ket hon|ly hon|ly than|goa (?:vo|chong)|co (?:vo|chong|con nho)"
            r"|(?:vo|chong) toi|my (?:spouse|husband|wife)|(?:i am |i'm )single|(?:never )?married"
            r"|divorced|widowed)\b|(?m:^single$)"
        ),
    ),
    (
        "religion",
        r"\b(?:theo dao|theo ton giao) +(?:phat(?: giao)?|thien chua(?: giao)?|cong giao|tin lanh|hoi giao|cao dai|hoa hao|an do giao)\b",
    ),
    (
        "ethnicity",
        r"\b(?:nguoi|dan toc) +(?:kinh(?! doanh)|tay|thai|muong|khmer|cham|e de|h'mong|mong|hoa|nung|dao)\b",
    ),
    (
        "appearance",
        r"\b(?:cao|nang|chieu cao|can nang|height|weight) +\d+(?:[.,]\d+)? *(?:cm|kg|lbs?|m\d{0,2})\b",
    ),
    (
        "hometown",
        (
            r"\b(?:que o|toi den tu|sinh ra (?:tai|o)|(?:i am |i'm )from|originally from|born in)"
            r" +(?=[^\W\d_])[^\n,.;|]+?(?= *(?:[,.;|\n]|$| va | and ))"
        ),
    ),
    (
        "address",
        r"\b(?:dang )?(?:song|cu tru|thuong tru) (?:tai|o) +[^\n;|.]+|\b(?:i live|residing) (?:at|in) +[^\n;|.]+|\b(?:so +)?\d{1,5}(?:[/-]\d{1,5})* +(?:duong|pho|ngo|hem) +[^\n;|.]+",
    ),
)
TEXT_RULES = tuple(
    (kind, re.compile(pattern, re.IGNORECASE)) for kind, pattern in _PATTERNS
)
CONTEXT_RULES = tuple(
    (kind, re.compile(pattern, re.IGNORECASE)) for kind, pattern in _CONTEXT_PATTERNS
)

VIETNAMESE_NAME = re.compile(
    r"\b(?i:Nguyễn|Nguyen|Trần|Tran|Lê|Le|Phạm|Pham|Hoàng|Hoang|Huỳnh|Huynh|Phan|Vũ|Vu|Võ|Vo|"
    r"Đặng|Dang|Bùi|Bui|Đỗ|Hồ|Ngô|Ngo|Dương|Duong|Lý|Ly|Trương|Truong|Đinh|Dinh|Lưu|Luu)"
    r"(?: +[A-ZÀ-ÖØ-ÞĐĂĨŨƠƯẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲỴỶỸ][^\W\d_]+){1,4}\b"
)

FIELD_NAME = re.compile(_LABEL, re.IGNORECASE)
PROTECTED_FIELDS = frozenset(LABELS) | {
    "social_url",
    "name",
    "dob",
    "age",
    "photo",
    "birth_year",
    "phone_number",
}
