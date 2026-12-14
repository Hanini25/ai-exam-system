/**
 * One SVG icon family for the whole app (Phosphor, outline style) instead of emoji.
 * Usage: <Icon n="download" />  · decorative by default (aria-hidden); pass label="..." when the icon is the only content.
 */
import {
  ArrowClockwise, ArrowCounterClockwise, Archive, Blueprint, Books, Buildings, CalendarCheck, Certificate, ChalkboardTeacher,
  ChartLineUp, ClipboardText, Notepad, PenNib, PencilLine, Ranking, Scan, Scroll, Stamp, Student, Vault, Barbell, Compass, Hourglass, RocketLaunch, Star, ArrowLeft, Armchair, Backpack, Bank, Bell, BellSlash, BookOpen, BookOpenText,
  Brain, CalendarBlank, Camera, CaretLeft, ChartBar, ChatCircleText, Check, CheckCircle, CheckSquare, Cloud, Database,
  Desktop, DeviceMobile, DownloadSimple, Exam, Eye, FileArrowDown, FilePdf, FileText, Fire, FloppyDisk, GearSix, GraduationCap,
  House, Image, Info, Key, Laptop, Leaf, Lightbulb, Lightning, List, ListChecks, Lock, MagnifyingGlass, Medal, Megaphone,
  Microphone, Moon, NotePencil, Paperclip, PencilSimple, Plant, Plugs, Printer, Question, Receipt, Robot, Ruler, SealCheck,
  ShieldCheck, SignOut, Sparkle, Sun, Target, Trash, Tray, TrayArrowDown, Trophy, UploadSimple, Users, Warning, WarningCircle,
  WifiHigh, X, XCircle,
} from "@phosphor-icons/react";

const MAP = {
  home: House, users: Users, bank: Bank, book: BookOpen, ruler: Ruler, gear: GearSix, database: Database,
  question: Question, import: TrayArrowDown, file: FileText, desktop: Desktop, calendar: CalendarBlank, chart: ChartBar,
  trophy: Trophy, lock: Lock, receipt: Receipt, ai: Sparkle, check: Check, checkCircle: CheckCircle, checkSquare: CheckSquare,
  camera: Camera, target: Target, medal: Medal, review: NotePencil, menu: List, back: CaretLeft, arrowLeft: ArrowLeft,
  key: Key, phone: DeviceMobile, logout: SignOut, moon: Moon, sun: Sun, bell: Bell, bellOff: BellSlash, x: X, xCircle: XCircle,
  download: DownloadSimple, fileDown: FileArrowDown, pdf: FilePdf, upload: UploadSimple, refresh: ArrowClockwise,
  undo: ArrowCounterClockwise, search: MagnifyingGlass, save: FloppyDisk, trash: Trash, warning: Warning,
  warningCircle: WarningCircle, edit: PencilSimple, eye: Eye, mic: Microphone, robot: Robot, cloud: Cloud, leaf: Leaf,
  plug: Plugs, laptop: Laptop, image: Image, paperclip: Paperclip, megaphone: Megaphone, seat: Armchair, backpack: Backpack,
  bolt: Lightning, fire: Fire, sprout: Plant, printer: Printer, bulb: Lightbulb, bookAnswer: BookOpenText, chat: ChatCircleText,
  grad: GraduationCap, exam: Exam, info: Info, shield: ShieldCheck, seal: SealCheck, wifi: WifiHigh, tray: Tray,
  list: ListChecks, brain: Brain,
  // exam-hall concept icons
  board: ChalkboardTeacher, student: Student, buildings: Buildings, books: Books, blueprint: Blueprint, archive: Archive,
  scan: Scan, scroll: Scroll, stamp: Stamp, pen: PenNib, calCheck: CalendarCheck, chartUp: ChartLineUp, ranking: Ranking,
  vault: Vault, clipboard: ClipboardText, certificate: Certificate, pencil: PencilLine, notepad: Notepad, barbell: Barbell, star: Star, compass: Compass, rocket: RocketLaunch, hourglass: Hourglass,
};

/** Badge code (from the backend) -> icon name. */
export const BADGE_ICON = { first_test: "target", practice_1: "edit", practice_5: "book", practice_20: "barbell", streak_3: "fire",
  streak_7: "bolt", score_80: "star", perfect: "seal", explorer: "compass", co_master: "grad", rising_star: "rocket" };

export default function Icon({ n, label, weight = "regular", className = "", ...rest }) {
  const C = MAP[n] || Question;
  return (
    <C className={`ico ${className}`} weight={weight} aria-hidden={label ? undefined : true} aria-label={label}
      role={label ? "img" : undefined} {...rest} />
  );
}
