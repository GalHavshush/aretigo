import type { Dictionary } from "./translate";

// Hebrew, so far only for the screens of the Hebrew design (step 78a): the rest falls back to English until
// step 78b. The wording avoids gendered forms where Hebrew allows: plural imperatives ("שמרו") and the first
// person future for answers ("אגיע"). Where a word has to be gendered it uses the slash form ("מאמן/ת").
export const he: Dictionary = {
  "rsvp.going": "אגיע",
  "rsvp.maybe": "אולי",
  "rsvp.notGoing": "לא אגיע",

  "role.owner": "בעלים",
  "role.coach": "מאמן/ת",
  "role.member": "מתאמנ/ת",

  "common.cancel": "ביטול",
  "common.cancelled": "בוטל",
  "common.system": "מערכת",
  "common.tryAgain": "נסו שוב",

  "tabs.home": "בית",
  "tabs.schedule": "לוח שיעורים",
  "tabs.reports": "דוחות",
  "tabs.timeline": "השיעורים שלי",
  "tabs.settings": "הגדרות",

  "settings.title": "הגדרות",
  "settings.studio": "הסטודיו",
  "settings.classTypes": "סוגי שיעורים",
  "settings.weeklyClasses": "שיעורים שבועיים",
  "settings.groups": "קבוצות",
  "settings.preferences": "העדפות",
  "settings.account": "חשבון",
  "settings.languageSystem": "מערכת ({name})",
  "settings.mondayStart": "השבוע מתחיל ביום שני",
  "account.appearance": "מראה",
  "account.language": "שפה",
  "language.restartTitle": "להפעיל מחדש את האפליקציה?",
  "language.restartBody": "האפליקציה תופעל מחדש כדי להחליף יחד את כיוון הקריאה והגופן.",
  "language.restartConfirm": "הפעילו מחדש",
  "account.signOut": "התנתקות",
  "appearance.auto": "אוטומטי",
  "appearance.light": "בהיר",
  "appearance.dark": "כהה",

  "schedule.thisWeek": "השבוע",
  "schedule.nextWeek": "השבוע הבא",
  "schedule.lastWeek": "השבוע שעבר",
  "schedule.previousWeek": "הקודם",
  "schedule.followingWeek": "הבא",
  "schedule.nothingThisWeek": "אין שיעורים השבוע.",
  "schedule.nothingToday": "אין שיעורים היום.",
  "schedule.next": "הבא",
  "schedule.needsAnswer": "ממתינים לתשובה",
  "schedule.allGroups": "הכול",
  "schedule.newClass": "שיעור חדש",

  "session.back": "חזרה ללוח השיעורים",
  "session.coach": "מאמן/ת",
  "session.about": "על השיעור",
  "session.nobody": "עוד אף אחד לא ענה.",
  "session.yourPlan": "התוכנית שלך",
  "session.cancelled": "השיעור בוטל.",
  "plan.notAnswered": "ללא תשובה",

  "home.hi": "היי {name}",
  "home.nextClasses": "השיעורים הקרובים",
  "home.fromCoaches": "הערה אחרונה מהמאמן/ת",

  "timeline.title": "ציר זמן",
  "timeline.group": "קבוצה",
  "timeline.groupPick": "העברה לקבוצה",
  "timeline.upcoming": "בקרוב",
  "timeline.plan": "תשובה: {plan}",

  "groups.title": "קבוצות",

  "classTypes.formEdit": "עריכת סוג שיעור",
  "classTypes.name": "שם",
  "classTypes.description": "מה המתאמנים רואים",
  "classTypes.mode": "איך מצטרפים",
  "classTypes.rsvp": "אישור הגעה",
  "classTypes.booking": "הרשמה",
  "classTypes.groups": "למי זה מיועד",
  "classTypes.everyone": "לכולם",
  "classTypes.groupsHint": "בלי בחירה, השיעור לכולם. כרגע זו רק תווית: אף אחד לא נחסם.",
  "classTypes.colour": "צבע בלוח השיעורים",
  "classTypes.save": "שמרו",
};
