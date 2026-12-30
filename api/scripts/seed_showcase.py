"""Two realistic studios (one English, one Hebrew) for the website screenshots and the hosted demo,
which `.github/workflows/reset-demo.yml` refills every night.

Run against the THROWAWAY database only; it wipes every table first:

    docker exec studio-platform-db-1 psql -U postgres -c "CREATE DATABASE aretigo_showcase"
    export DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:5434/aretigo_showcase
    uv run alembic upgrade head
    uv run python scripts/seed_showcase.py

Everything is relative to today (six weeks of history, four weeks ahead), so the data always looks
current. Re-run it any day to refresh. Every login uses the password `showcase-pass`.
"""

import asyncio
import os
import random
import sys
import uuid
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.models import (
    ClassReport,
    ClassSeries,
    ClassSession,
    ClassType,
    ClassTypeGroup,
    Group,
    Membership,
    Participant,
    ParticipantNote,
    Rsvp,
    Tenant,
    User,
)
from app.security import hash_password

DB_NAME = "aretigo_showcase"
PASSWORD = "showcase-pass"
WEEKS_BACK, WEEKS_AHEAD = 6, 4

EN_FIRST = [
    "Emily",
    "Olivia",
    "Sophie",
    "Charlotte",
    "Grace",
    "Hannah",
    "Chloe",
    "Lily",
    "Ella",
    "Zoe",
    "Nora",
    "Ruby",
    "Isla",
    "Amelia",
    "Maya",
    "Daniel",
    "Ethan",
    "Noah",
    "Lucas",
    "Owen",
    "Caleb",
    "Nathan",
    "Isaac",
    "Julian",
    "Adam",
    "Ryan",
    "Jacob",
    "Miles",
    "Theo",
    "Leo",
    "Priscilla",
    "Naomi",
    "Tessa",
    "Harper",
    "Willa",
    "Imogen",
    "Freya",
    "Iris",
    "Clara",
    "June",
    "Alex",
    "Sam",
    "Jordan",
    "Casey",
]
EN_LAST = [
    "Carter",
    "Bennett",
    "Hughes",
    "Foster",
    "Reed",
    "Collins",
    "Murphy",
    "Cooper",
    "Bailey",
    "Rivera",
    "Cole",
    "Hayes",
    "Price",
    "Sullivan",
    "Ward",
    "Brooks",
    "Powell",
    "Long",
    "Patel",
    "Nguyen",
    "Okafor",
    "Kim",
    "Singh",
    "Morales",
    "Fischer",
    "Lindgren",
    "Walsh",
    "Hartley",
    "Whitaker",
    "Delgado",
    "Moreau",
    "Novak",
    "Rossi",
    "Tanaka",
    "Larsen",
    "Quinn",
    "Sutton",
    "Marsh",
    "Pierce",
    "Doyle",
]

# (Hebrew, how it is written in an email)
HE_FIRST = [
    ("נועה", "noa"),
    ("מאיה", "maya"),
    ("תמר", "tamar"),
    ("שירה", "shira"),
    ("יעל", "yael"),
    ("רוני", "roni"),
    ("הילה", "hila"),
    ("ענת", "anat"),
    ("מיכל", "michal"),
    ("דנה", "dana"),
    ("ליאור", "lior"),
    ("אורית", "orit"),
    ("גל", "gal"),
    ("עדי", "adi"),
    ("ספיר", "sapir"),
    ("אביב", "aviv"),
    ("רותם", "rotem"),
    ("לילך", "lilach"),
    ("נטע", "neta"),
    ("אלה", "ela"),
    ("יובל", "yuval"),
    ("איתי", "itay"),
    ("עומר", "omer"),
    ("אורי", "uri"),
    ("נדב", "nadav"),
    ("עידו", "ido"),
    ("רן", "ran"),
    ("תום", "tom"),
    ("אמיר", "amir"),
    ("שחר", "shachar"),
    ("דור", "dor"),
    ("אלון", "alon"),
    ("גיא", "guy"),
    ("יונתן", "yonatan"),
    ("אסף", "assaf"),
    ("מור", "mor"),
    ("ניר", "nir"),
    ("הדר", "hadar"),
    ("טל", "tal"),
    ("קרן", "keren"),
]
HE_LAST = [
    ("כהן", "cohen"),
    ("לוי", "levi"),
    ("מזרחי", "mizrahi"),
    ("פרץ", "peretz"),
    ("ביטון", "biton"),
    ("אברהם", "avraham"),
    ("דהן", "dahan"),
    ("שפירא", "shapira"),
    ("אזולאי", "azulay"),
    ("גולן", "golan"),
    ("רוזן", "rosen"),
    ("ברק", "barak"),
    ("חיים", "haim"),
    ("סגל", "segal"),
    ("פרידמן", "friedman"),
    ("נחום", "nahum"),
    ("שלום", "shalom"),
    ("אילן", "ilan"),
    ("מלכה", "malka"),
    ("עמר", "amar"),
    ("טל", "tal"),
    ("אוחיון", "ohayon"),
    ("זכאי", "zakai"),
    ("בן דוד", "bendavid"),
    ("קפלן", "kaplan"),
    ("שמעוני", "shimoni"),
    ("יוסף", "yosef"),
]

# Texts. Per class type: description, two previews, three summaries. Shared: what went well, what
# needs work, observations, notes about a person.
EN = {
    "studio": {"name": "Larkspur Studio", "slug": "larkspur-studio", "tz": "America/New_York"},
    "groups": ("Adults", "Teens"),
    "people": [
        ("larkspur-owner", "Hannah Brooks", "owner"),
        ("priya@larkspur.example", "Priya Nair", "coach"),
        ("marcus@larkspur.example", "Marcus Webb", "coach"),
        ("tom@larkspur.example", "Tom Ellison", "coach"),
    ],
    "types": {
        "reformer": (
            "Reformer Pilates",
            "purple",
            "booking",
            10,
            None,
            "Controlled, low-impact work on the reformer. Builds deep core strength and posture. All levels welcome; small groups, so book ahead.",
            [
                "Footwork and a long spine series today. Springs a little lighter than usual.",
                "Focus on hips and the back body, with the box. Wear grip socks.",
            ],
            [
                "A steady group. Most people held the single-leg series with good control.",
                "Lots of progress on the roll-down; the group finally stopped rushing it.",
                "A quiet, focused session. We spent extra time on pelvic placement.",
            ],
        ),
        "vinyasa": (
            "Vinyasa Flow",
            "green",
            "rsvp",
            None,
            None,
            "A flowing, breath-led practice that links movement to breath. Strong but never rushed. Bring a mat and water.",
            [
                "A slow build toward a peak pose, with plenty of hip openers first.",
                "Sun salutations, standing balance, and a long final rest.",
            ],
            [
                "Good energy in the room. We worked through the balance sequence twice.",
                "The group settled into the breathing early, which made the standing work smoother.",
                "A gentle flow after a busy week; most people stayed for the long rest.",
            ],
        ),
        "strength": (
            "Strength & Conditioning",
            "orange",
            "booking",
            12,
            None,
            "Coach-led strength work: squat, hinge, press, pull, then a short finisher. Weights are scaled to you.",
            [
                "Heavy day: back squats and a rowing finisher. Bring a towel.",
                "Deadlift technique first, then a circuit with kettlebells.",
            ],
            [
                "Strong session. Several people added weight to their squat.",
                "Good technique on the hinge today; the circuit was tough and the group pushed through.",
                "A full room and a lot of effort. We finished with a short core block.",
            ],
        ),
        "mobility": (
            "Mobility Lab",
            "blue",
            "rsvp",
            None,
            None,
            "Slow, deliberate work to open the hips, spine and shoulders. A good complement to heavier training days.",
            [
                "Thoracic spine and shoulders today. Light and slow.",
                "Hips and ankles, with some loaded stretching.",
            ],
            [
                "A calm session; everyone left looking looser than they arrived.",
                "We spent most of the time on shoulder rotation, which the group found useful.",
                "Good attendance for a lunchtime class. Plenty of questions about ankle range.",
            ],
        ),
        "teen": (
            "Teen Strength",
            "peach",
            "rsvp",
            None,
            "Teens",
            "Fundamental strength and movement for ages 13 to 17. Fun, supportive, and focused on good technique.",
            [
                "Learning the squat pattern and a few bodyweight games.",
                "Pull-up progressions and some partner work.",
            ],
            [
                "A lively group; technique on the squat is coming along nicely.",
                "Good effort all round. A couple of new faces joined and settled in quickly.",
                "Worked on pull-up progressions; two people got their first strict rep.",
            ],
        ),
    },
    "schedule": [  # (type, weekday 0=Mon, "HH:MM", minutes, coach index)
        ("reformer", 0, "09:00", 55, 1),
        ("reformer", 1, "07:30", 55, 1),
        ("reformer", 3, "18:30", 55, 1),
        ("reformer", 5, "09:00", 55, 1),
        ("vinyasa", 0, "18:30", 60, 1),
        ("vinyasa", 2, "07:00", 60, 1),
        ("vinyasa", 4, "07:30", 60, 1),
        ("vinyasa", 6, "10:00", 75, 1),
        ("strength", 0, "07:00", 50, 2),
        ("strength", 1, "18:30", 50, 2),
        ("strength", 3, "07:00", 50, 2),
        ("strength", 5, "10:30", 50, 2),
        ("mobility", 2, "18:00", 45, 3),
        ("mobility", 4, "12:15", 45, 3),
        ("teen", 1, "16:30", 60, 3),
        ("teen", 3, "16:30", 60, 3),
    ],
    "went_well": [
        "Everyone arrived on time and the warm-up flowed.",
        "Good energy and good questions.",
        "Clear cues landed; people corrected themselves.",
        "A supportive room; newer people were looked after.",
    ],
    "needs_work": [
        "A couple of people rushed the slow tempo work.",
        "Warm-up ran long; trim it next time.",
        "Set-up between blocks took too long.",
        "Two people need an easier option on the hardest block.",
    ],
    "observations": [
        "Attendance is up on last month.",
        "Several regulars asked about adding a weekend class.",
        "A few members are ready for a heavier load.",
        "The Thursday evening class keeps filling first.",
    ],
    "notes": [
        "Moving much better through the hips than last month.",
        "Mentioned a tight right shoulder; keep an eye on overhead work.",
        "Great focus today. Ready to progress to the next variation.",
        "Coming back from a minor knee niggle; scale the lunges.",
        "Brought a friend along and clearly loved it.",
        "Has been consistent for six weeks. Worth a word of encouragement.",
        "Struggles with the tempo on the slow reps; give a cue next time.",
        "Asked about private sessions; follow up.",
    ],
}

HE = {
    "studio": {"name": "סטודיו גלים", "slug": "studio-galim", "tz": "Asia/Jerusalem"},
    "groups": ("מבוגרים", "בני נוער"),
    "people": [
        ("galim-owner", "נועה שפירא", "owner"),
        ("michal@galim.example.org", "מיכל ברק", "coach"),
        ("yoav@galim.example.org", "יואב כהן", "coach"),
        ("daniel@galim.example.org", "דניאל אברהם", "coach"),
    ],
    "types": {
        "reformer": (
            "פילאטיס מכשירים",
            "purple",
            "booking",
            10,
            None,
            "עבודה מדויקת ועדינה על הרפורמר. מחזקת את שרירי הליבה ומשפרת יציבה. מתאים לכל הרמות; הקבוצות קטנות, כדאי להירשם מראש.",
            [
                "היום: עבודת רגליים וסדרת עמוד שדרה ארוכה. הקפיצים קצת קלים מהרגיל.",
                "דגש על האגן והגב האחורי, עם הקופסה. כדאי להגיע עם גרביים מונעות החלקה.",
            ],
            [
                "קבוצה יציבה. רוב המתאמנים שמרו על שליטה טובה בסדרת רגל אחת.",
                "התקדמות יפה בגלגול החוליות; הקבוצה הפסיקה לרוץ.",
                "שיעור שקט ומרוכז. הקדשנו זמן נוסף למיקום האגן.",
            ],
        ),
        "vinyasa": (
            "יוגה וינימאסה",
            "green",
            "rsvp",
            None,
            None,
            "תרגול זורם שמחבר בין תנועה לנשימה. חזק אבל לא ממהר. כדאי להביא מזרן ובקבוק מים.",
            [
                "בנייה איטית לקראת תנוחת שיא, עם הרבה פתיחות אגן לפני כן.",
                "ברכות לשמש, איזונים בעמידה ושוואסנה ארוכה.",
            ],
            [
                "אנרגיה טובה בחדר. עברנו על סדרת האיזונים פעמיים.",
                "הקבוצה נכנסה לנשימה מוקדם, וזה הקל על העבודה בעמידה.",
                "זרימה עדינה אחרי שבוע עמוס; רוב המתאמנים נשארו להרפיה הארוכה.",
            ],
        ),
        "strength": (
            "כוח וקונדישנינג",
            "orange",
            "booking",
            12,
            None,
            "אימון כוח בהנחיית מאמן: סקוואט, מתח, דחיפה, משיכה וסיום קצר. המשקלים מותאמים לכל אחד.",
            [
                "יום כבד: סקוואט אחורי וסיום חתירה. כדאי להביא מגבת.",
                "קודם טכניקת דדליפט, ואחר כך מעגל עם קטלבלס.",
            ],
            [
                "אימון חזק. כמה מתאמנים הוסיפו משקל בסקוואט.",
                "טכניקה טובה בתנועת הדדליפט; המעגל היה קשה והקבוצה התמידה.",
                "חדר מלא והרבה מאמץ. סיימנו עם בלוק ליבה קצר.",
            ],
        ),
        "mobility": (
            "מוביליטי וגמישות",
            "blue",
            "rsvp",
            None,
            None,
            "עבודה איטית ומדויקת לפתיחת האגן, עמוד השדרה והכתפיים. השלמה מצוינת לימי אימון כבדים.",
            ["עמוד שדרה חזי וכתפיים. קל ואיטי.", "אגן וקרסוליים, עם מתיחות בעומס."],
            [
                "שיעור רגוע; כולם יצאו רפויים יותר משנכנסו.",
                "הקדשנו את רוב הזמן לסיבובי כתף, והקבוצה מצאה את זה שימושי.",
                "נוכחות טובה לשיעור צהריים. היו הרבה שאלות על טווח תנועה בקרסול.",
            ],
        ),
        "teen": (
            "כוח לנוער",
            "peach",
            "rsvp",
            None,
            "בני נוער",
            "כוח ותנועה בסיסיים לגילאי 13 עד 17. מהנה, תומך וממוקד בטכניקה נכונה.",
            ["לומדים את תבנית הסקוואט ומשחקי משקל גוף.", "התקדמות במתח ועבודה בזוגות."],
            [
                "קבוצה תוססת; הטכניקה בסקוואט משתפרת יפה.",
                "מאמץ טוב מכולם. כמה פנים חדשות הצטרפו והתאקלמו מהר.",
                "עבדנו על התקדמות במתח; שניים הצליחו חזרה קפדנית ראשונה.",
            ],
        ),
    },
    "schedule": [  # weekday 0=Mon ... 6=Sun
        ("reformer", 6, "09:00", 55, 1),
        ("reformer", 1, "07:30", 55, 1),
        ("reformer", 3, "19:00", 55, 1),
        ("reformer", 4, "08:30", 55, 1),
        ("vinyasa", 6, "18:30", 60, 3),
        ("vinyasa", 0, "07:00", 60, 3),
        ("vinyasa", 2, "18:30", 60, 3),
        ("vinyasa", 4, "09:30", 60, 3),
        ("strength", 6, "07:00", 50, 2),
        ("strength", 1, "18:30", 50, 2),
        ("strength", 3, "07:00", 50, 2),
        ("strength", 3, "17:30", 50, 2),
        ("mobility", 0, "18:00", 45, 1),
        ("mobility", 2, "12:15", 45, 1),
        ("teen", 0, "16:30", 60, 2),
        ("teen", 2, "16:30", 60, 2),
    ],
    "went_well": [
        "כולם הגיעו בזמן והחימום זרם.",
        "אנרגיה טובה ושאלות טובות.",
        "ההנחיות היו ברורות ואנשים תיקנו את עצמם.",
        "חדר תומך; החדשים קיבלו יחס טוב.",
    ],
    "needs_work": [
        "כמה אנשים מיהרו בעבודה האיטית.",
        "החימום התארך; כדאי לקצר בפעם הבאה.",
        "המעברים בין הבלוקים לקחו יותר מדי זמן.",
        "שני מתאמנים צריכים גרסה קלה יותר לבלוק הקשה.",
    ],
    "observations": [
        "הנוכחות עלתה לעומת החודש שעבר.",
        "כמה ותיקים שאלו על שיעור בסוף שבוע.",
        "כמה מתאמנים מוכנים למשקל כבד יותר.",
        "שיעור יום חמישי בערב ממשיך להתמלא ראשון.",
    ],
    "notes": [
        "נעה הרבה יותר טוב דרך האגן מאשר בחודש שעבר.",
        "הזכיר כתף ימין תפוסה; כדאי לשים לב בעבודה מעל הראש.",
        "ריכוז מצוין היום. מוכן להתקדם לווריאציה הבאה.",
        "חוזר מכאב קל בברך; כדאי להקל על המכרעים.",
        "הביאה חברה והיה ברור שנהנו.",
        "עקבית כבר שישה שבועות. כדאי מילה טובה.",
        "מתקשה בקצב בחזרות האיטיות; כדאי לתת הנחיה בפעם הבאה.",
        "שאלה על אימונים אישיים; לחזור אליה.",
    ],
}


def make_names(lang: str, rng: random.Random, count: int):
    """(display name, email) pairs, unique."""
    names, seen = [], set()
    while len(names) < count:
        if lang == "en":
            first, last = rng.choice(EN_FIRST), rng.choice(EN_LAST)
            name, email = f"{first} {last}", f"{first}.{last}@example.com".lower()
        else:
            (hf, lf), (hl, ll) = rng.choice(HE_FIRST), rng.choice(HE_LAST)
            name, email = f"{hf} {hl}", f"{lf}.{ll}@example.org".replace(" ", "")
        if email not in seen:
            seen.add(email)
            names.append((name, email))
    return names


async def seed_studio(
    db: AsyncSession, lang: str, data: dict, member_count: int, password_hash: str
):
    rng = random.Random(7 if lang == "en" else 11)
    tz = ZoneInfo(data["studio"]["tz"])
    tenant = Tenant(
        name=data["studio"]["name"],
        slug=data["studio"]["slug"],
        timezone=data["studio"]["tz"],
        modules=["booking"],
        default_locale=lang,  # the language its emails are written in
    )
    db.add(tenant)
    await db.flush()

    adults, teens = (Group(tenant_id=tenant.id, name=n) for n in data["groups"])
    db.add_all([adults, teens])
    await db.flush()

    # The big tables get their ids here, not from the database, so SQLAlchemy sends many rows in one trip.
    # From GitHub to Neon that is seconds instead of minutes, and the wipe locks everyone out meanwhile.
    # people: staff first, then members (the last ~15% are teens)
    staff = data["people"]
    members = make_names(lang, rng, member_count)
    users, roles = {}, {}
    for email, name, role in staff + [(e, n, "member") for n, e in members]:
        user = User(
            id=uuid.uuid4(), email=email, name=name, password_hash=password_hash, locale=lang
        )
        db.add(user)
        users[email], roles[email] = user, role
    await db.flush()
    db.add_all(
        Membership(id=uuid.uuid4(), tenant_id=tenant.id, user_id=u.id, role=roles[e])
        for e, u in users.items()
    )

    teen_from = int(len(members) * 0.85)
    teen_emails = {e for _, e in members[teen_from:]}
    participants = {}
    for email, user in users.items():
        group = teens if email in teen_emails else adults
        p = Participant(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            user_id=user.id,
            name=user.name,
            group_id=group.id,
        )
        db.add(p)
        participants[email] = p
    await db.flush()
    member_ps = [participants[e] for _, e in members]
    teen_ps = [participants[e] for e in teen_emails]

    # class types and weekly series
    types = {}
    for key, (name, colour, mode, cap, group, desc, _, _) in data["types"].items():
        ct = ClassType(
            tenant_id=tenant.id, name=name, colour=colour, attendance_mode=mode, description=desc
        )
        db.add(ct)
        await db.flush()
        if group:
            db.add(ClassTypeGroup(tenant_id=tenant.id, class_type_id=ct.id, group_id=teens.id))
        types[key] = (ct, cap)

    today = datetime.now(tz).date()
    first_day = today - timedelta(weeks=WEEKS_BACK)
    last_day = today + timedelta(weeks=WEEKS_AHEAD)
    staff_users = {i: u for i, u in enumerate([users[e] for e, _, _ in staff])}  # 0 = owner
    sessions = []  # (session, key, cap, is_past)
    now = datetime.now(UTC)
    for key, weekday, hhmm, minutes, coach_i in data["schedule"]:
        ct, cap = types[key]
        coach = staff_users[coach_i]
        series = ClassSeries(
            tenant_id=tenant.id,
            class_type_id=ct.id,
            coach_id=coach.id,
            weekday=weekday,
            start_time=time.fromisoformat(hhmm),
            duration_minutes=minutes,
            capacity=cap,
            first_date=first_day,
        )
        db.add(series)
        await db.flush()
        day = first_day + timedelta(days=(weekday - first_day.weekday()) % 7)
        while day <= last_day:
            starts = datetime.combine(day, time.fromisoformat(hhmm), tzinfo=tz).astimezone(UTC)
            preview = (
                rng.choice(data["types"][key][6]) if rng.random() < 0.6 and starts > now else None
            )
            s = ClassSession(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                class_type_id=ct.id,
                coach_id=coach.id,
                starts_at=starts,
                ends_at=starts + timedelta(minutes=minutes),
                preview=preview,
                capacity=cap,
                series_id=series.id,
                series_slot=starts,
                status="scheduled",  # these two are the defaults: spelled out, nothing has to be read back
                is_overridden=False,
            )
            db.add(s)
            sessions.append((s, key, cap, starts < now))
            day += timedelta(days=7)
    await db.flush()

    # each member has a favourite type and a "keenness" that decides how often they show up
    favourite = {p.id: rng.choice(list(types)) for p in member_ps}
    keen = {p.id: rng.uniform(0.15, 0.9) for p in member_ps}
    for s, key, cap, past in sessions:
        pool = (
            teen_ps
            if key == "teen"
            else [p for p in member_ps if p not in teen_ps or rng.random() < 0.2]
        )
        want = (
            rng.randint(7, 12)
            if cap is None
            else (
                cap
                if (not past and s.starts_at < now + timedelta(days=4))
                else rng.randint(max(4, cap - 4), cap)
            )
        )
        if key == "teen":
            want = rng.randint(4, min(9, len(pool)))
        picks = sorted(
            pool,
            key=lambda p, key=key: (
                -keen[p.id] * (2.2 if favourite[p.id] == key else 1) * rng.random()
            ),
        )[: want + 6]
        going, extra = picks[:want], picks[want : want + 6]
        for p in going:
            r = Rsvp(tenant_id=tenant.id, session_id=s.id, participant_id=p.id, status="going")
            if past:
                r.attended = rng.random() < 0.88
                r.confirmed_at = s.starts_at - timedelta(hours=rng.randint(1, 20))
            db.add(r)
        for p in extra[: rng.randint(1, 3)]:  # a few not coming or unsure
            db.add(
                Rsvp(
                    tenant_id=tenant.id,
                    session_id=s.id,
                    participant_id=p.id,
                    status=rng.choice(["not_going", "maybe"]),
                )
            )
        if cap and not past and s.starts_at < now + timedelta(days=4) and key != "teen":
            for i, p in enumerate(extra[3:5]):  # a short waitlist on the nearest full classes
                db.add(
                    Rsvp(
                        tenant_id=tenant.id,
                        session_id=s.id,
                        participant_id=p.id,
                        status="waitlist",
                        waitlisted_at=now - timedelta(hours=5 - i),
                    )
                )
        if past and s.starts_at < now - timedelta(hours=3) and rng.random() < 0.9:
            texts = data["types"][key][7]
            db.add(
                ClassReport(
                    session_id=s.id,
                    tenant_id=tenant.id,
                    author_id=s.coach_id,
                    summary=rng.choice(texts),
                    went_well=rng.choice(data["went_well"]),
                    needs_work=rng.choice(data["needs_work"]) if rng.random() < 0.6 else None,
                    observations=rng.choice(data["observations"]) if rng.random() < 0.5 else None,
                    submitted_at=s.ends_at + timedelta(minutes=rng.randint(10, 90)),
                )
            )
            for p in rng.sample(going, min(2, len(going))):
                if rng.random() < 0.7:
                    db.add(
                        ParticipantNote(
                            id=uuid.uuid4(),
                            tenant_id=tenant.id,
                            participant_id=p.id,
                            session_id=s.id,
                            author_id=s.coach_id,
                            body=rng.choice(data["notes"]),
                            shared_with_member=rng.random() < 0.5,
                            created_at=s.ends_at,
                        )
                    )
    await db.flush()
    return tenant, len(members) + len(staff), len(sessions)


async def main() -> None:
    url = os.environ.get("DATABASE_URL", "")
    # The name itself, not the end of the address: Neon's ends with `?ssl=require`.
    if not url or make_url(url).database != DB_NAME:
        sys.exit(f"Refusing to run: DATABASE_URL must point at the throwaway '{DB_NAME}' database.")
    engine = create_async_engine(url)
    password_hash = hash_password(PASSWORD)
    async with AsyncSession(engine) as db, db.begin():
        await db.execute(text("TRUNCATE users, tenants, login_attempts RESTART IDENTITY CASCADE"))
        for lang, data, count in (("en", EN, 60), ("he", HE, 60)):
            tenant, people, sessions = await seed_studio(db, lang, data, count, password_hash)
            print(f"{tenant.name}: {people} people, {sessions} sessions")
    await engine.dispose()
    print(
        f"Logins: larkspur-owner / galim-owner (no @: easier to type in the simulator), password {PASSWORD}"
    )


if __name__ == "__main__":
    asyncio.run(main())
