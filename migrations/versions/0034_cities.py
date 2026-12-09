"""cities

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-09

The city list moves from frontend/src/lib/cities.js into the database
(models.City, app/routers/cities.py), so admins add or rename cities from
the Cities screen without a new app version. Seeded with every city that
list had, under the same keys users/events/venues already store, and the
Arabic/Hebrew names from frontend/src/lib/i18n.jsx.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0034"
down_revision: Union[str, None] = "0033"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (key, Arabic name, Hebrew name), in the order cities.js listed them.
CITIES = [
    ('nazareth', 'الناصرة', 'נצרת'),
    ('nof_hagalil', 'نوف هجليل (الناصرة العليا)', 'נוף הגליל'),
    ('haifa', 'حيفا', 'חיפה'),
    ('maalot', 'معلوت', 'מעלות'),
    ('karmiel', 'كرمئيل', 'כרמיאל'),
    ('atlit', 'عتليت', 'עתלית'),
    ('jaffa_tel_aviv', 'يافا تل أبيب', 'יפו תל אביב'),
    ('acre', 'عكا', 'עכו'),
    ('jerusalem', 'القدس', 'ירושלים'),
    ('beit_hanina', 'بيت حنينا', 'בית חנינא'),
    ('shuafat', 'شعفاط', 'שועפאט'),
    ('at_tur', 'الطور', 'א-טור'),
    ('jabal_al_mukaber', 'جبل المكبر', "ג'בל מוכבר"),
    ('issawiya', 'العيسوية', 'עיסאוויה'),
    ('anata', 'عناتا', 'ענאתא'),
    ('kafr_aqab', 'كفر عقب', 'כפר עקב'),
    ('semiramis', 'سميراميس', 'סמירמיס'),
    ('shfaram', 'شفاعمرو', 'שפרעם'),
    ('sakhnin', 'سخنين', "סח'נין"),
    ('arrabe', 'عرابة', 'עראבה'),
    ('deir_hanna', 'دير حنا', 'דיר חנא'),
    ('majd_al_krum', 'مجد الكروم', "מג'ד אל-כרום"),
    ('kafr_kanna', 'كفر كنا', 'כפר כנא'),
    ('tamra', 'طمرة', 'טמרה'),
    ('kafr_yasif', 'كفر ياسيف', 'כפר יאסיף'),
    ('yirka', 'يركا', 'ירכא'),
    ('judeide_maker', 'الجديدة-المكر', "ג'דיידה-מכר"),
    ('maghar', 'المغار', "מע'אר"),
    ('beit_jann', 'بيت جن', "בית ג'ן"),
    ('daliyat_al_karmel', 'دالية الكرمل', 'דלית אל-כרמל'),
    ('isfiya', 'عسفيا', 'עספיא'),
    ('kafr_manda', 'كفر مندا', 'כפר מנדא'),
    ('nahf', 'نحف', 'נחף'),
    ('rameh', 'الرامة', 'ראמה'),
    ('bi_ina', 'البعنة', 'אל-בעינה'),
    ('sha_ab', 'شعب', 'שעב'),
    ('abu_sinan', 'أبو سنان', 'אבו סנאן'),
    ('julis', 'جولس', "ג'וליס"),
    ('jish', 'الجش', "ג'יש"),
    ('fassuta', 'فسوطة', 'פסוטה'),
    ('mi_ilya', 'المعيلية', 'מעיליא'),
    ('iksal', 'إكسال', 'איכסאל'),
    ('reineh', 'الرينة', 'ריינה'),
    ('tur_an', 'طرعان', 'טורעאן'),
    ('kabul', 'كابول', 'כאבול'),
    ('yafa_an_naseriyye', 'يافة الناصرة (يفيع)', 'יפיע'),
    ('ibillin', 'عبلين', 'אעבלין'),
    ('daburiyya', 'دبورية', 'דבוריה'),
    ('sajur', 'ساجور', "סאג'ור"),
    ('peki_in', 'البقيعة', 'פקיעין'),
    ('majdal_shams', 'مجدل شمس', "מג'דל שמס"),
    ('buqata', 'بقعاثا', 'בוקעאתא'),
    ('masade', 'مسعدة', 'מסעדה'),
    ('ein_qiniyye', 'عين قنيا', 'עין קנייא'),
    ('tayibe', 'الطيبة', 'טייבה'),
    ('qalansawe', 'قلنسوة', 'קלנסווה'),
    ('kafr_qasim', 'كفر قاسم', 'כפר קאסם'),
    ('baqa_al_gharbiyye', 'باقة الغربية', "באקה אל-ע'רביה"),
    ('umm_al_fahm', 'أم الفحم', 'אום אל-פחם'),
    ('tira', 'الطيرة', 'טירה'),
    ('jaljulia', 'جلجولية', "ג'לג'וליה"),
    ('kafr_bara', 'كفر برا', 'כפר ברא'),
    ('kafr_qara', 'كفر قرع', 'כפר קרע'),
    ('ar_ara', 'عرعرة', 'ערערה'),
    ('jatt', 'جت', "ג'ת"),
    ('musmus', 'مصمص', 'מסמוס'),
    ('zemer', 'زيمر', 'זמר'),
    ('rahat', 'رهط', 'רהט'),
    ('tel_sheva', 'تل السبع', 'תל שבע'),
    ('kuseife', 'كسيفة', 'כסייפה'),
    ('lakiya', 'اللقية', 'לקייה'),
    ('hura', 'حورة', 'חורה'),
    ('ar_arat_naqab', 'عرعرة النقب', 'ערערה בנגב'),
    ('segev_shalom', 'شقيب السلام', 'שגב שלום'),
]


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    # Guarded like 0033: 0001 creates tables straight from app/models.py on
    # any database bootstrapped after this model was added there.
    if "cities" not in set(inspector.get_table_names()):
        op.create_table(
            "cities",
            sa.Column("key", sa.String(), primary_key=True),
            sa.Column("name_ar", sa.String(), nullable=False),
            sa.Column("name_he", sa.String(), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True, server_default=sa.func.now()),
        )
    # Seed only the keys not there yet, so a re-run (or a table 0001 already
    # made and someone filled) never duplicates or overwrites a rename.
    existing = {row[0] for row in bind.execute(sa.text("SELECT key FROM cities"))}
    table = sa.table(
        "cities",
        sa.column("key", sa.String),
        sa.column("name_ar", sa.String),
        sa.column("name_he", sa.String),
        sa.column("is_active", sa.Boolean),
    )
    new_rows = [
        {"key": key, "name_ar": ar, "name_he": he, "is_active": True}
        for key, ar, he in CITIES
        if key not in existing
    ]
    if new_rows:
        op.bulk_insert(table, new_rows)


def downgrade() -> None:
    op.drop_table("cities")
