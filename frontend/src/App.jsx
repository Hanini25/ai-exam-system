import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import Layout from "./components/Layout";
import { Loading } from "./components/ui";
import { useAuth } from "./context/AuthContext";
import Academic from "./pages/admin/Academic";
import AuditLogs from "./pages/admin/AuditLogs";
import Settings from "./pages/admin/Settings";
import Database from "./pages/admin/Database";
import Templates from "./pages/admin/Templates";
import Users from "./pages/admin/Users";
import Dashboard from "./pages/common/Dashboard";
import Login from "./pages/common/Login";
import Verify from "./pages/common/Verify";
import Analytics from "./pages/faculty/Analytics";
import Documents from "./pages/faculty/Documents";
import Evaluation from "./pages/faculty/Evaluation";
import GeneratePaper from "./pages/faculty/GeneratePaper";
import PaperDetail from "./pages/faculty/PaperDetail";
import Papers from "./pages/faculty/Papers";
import QuestionBank from "./pages/faculty/QuestionBank";
import SubjectDetail from "./pages/faculty/SubjectDetail";
import Subjects from "./pages/faculty/Subjects";
import Tests from "./pages/faculty/Tests";
import MyResults from "./pages/student/MyResults";
import MyTests from "./pages/student/MyTests";
import Practice from "./pages/student/Practice";
import PracticePaper from "./pages/student/PracticePaper";
import MyPapers from "./pages/student/MyPapers";
import AnswerSheets from "./pages/faculty/AnswerSheets";
import TakeTest from "./pages/student/TakeTest";
import Imports from "./pages/faculty/Imports";
import Timetable from "./pages/faculty/Timetable";
import ClassProgress from "./pages/faculty/ClassProgress";
import Progress from "./pages/student/Progress";
import MyExams from "./pages/student/MyExams";

function RequireAuth({ roles, children }) {
  const { user, checking } = useAuth();
  const loc = useLocation();
  if (checking) return <Loading text="Checking your session..." />;
  if (!user) return <Navigate to="/login" state={{ from: loc.pathname }} replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />;
  return children;
}

const STAFF = ["admin", "faculty", "reviewer"];
const EDITORS = ["admin", "faculty"];

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/verify/:token" element={<Verify />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route index element={<Dashboard />} />
        {/* admin */}
        <Route path="/admin/users" element={<RequireAuth roles={["admin"]}><Users /></RequireAuth>} />
        <Route path="/admin/academic" element={<RequireAuth roles={["admin"]}><Academic /></RequireAuth>} />
        <Route path="/admin/templates" element={<RequireAuth roles={["admin"]}><Templates /></RequireAuth>} />
        <Route path="/admin/settings" element={<RequireAuth roles={["admin"]}><Settings /></RequireAuth>} />
        <Route path="/admin/database" element={<RequireAuth roles={["admin"]}><Database /></RequireAuth>} />
        <Route path="/admin/audit" element={<RequireAuth roles={["admin"]}><AuditLogs /></RequireAuth>} />
        {/* staff */}
        <Route path="/subjects" element={<RequireAuth roles={STAFF}><Subjects /></RequireAuth>} />
        <Route path="/subjects/:id" element={<RequireAuth roles={STAFF}><SubjectDetail /></RequireAuth>} />
        <Route path="/questions" element={<RequireAuth roles={STAFF}><QuestionBank /></RequireAuth>} />
        <Route path="/papers" element={<RequireAuth roles={STAFF}><Papers /></RequireAuth>} />
        <Route path="/papers/generate" element={<RequireAuth roles={EDITORS}><GeneratePaper /></RequireAuth>} />
        <Route path="/papers/:id" element={<RequireAuth roles={STAFF}><PaperDetail /></RequireAuth>} />
        <Route path="/tests" element={<RequireAuth roles={STAFF}><Tests /></RequireAuth>} />
        <Route path="/evaluation" element={<RequireAuth roles={STAFF}><Evaluation /></RequireAuth>} />
        <Route path="/evaluation/:testId" element={<RequireAuth roles={STAFF}><Evaluation /></RequireAuth>} />
        <Route path="/scripts" element={<RequireAuth roles={STAFF}><AnswerSheets /></RequireAuth>} />
        <Route path="/scripts/:id" element={<RequireAuth roles={STAFF}><AnswerSheets /></RequireAuth>} />
        <Route path="/analytics" element={<RequireAuth roles={STAFF}><Analytics /></RequireAuth>} />
        <Route path="/documents" element={<RequireAuth roles={STAFF}><Documents /></RequireAuth>} />
        <Route path="/imports" element={<RequireAuth roles={EDITORS}><Imports /></RequireAuth>} />
        <Route path="/imports/:id" element={<RequireAuth roles={EDITORS}><Imports /></RequireAuth>} />
        <Route path="/timetable" element={<RequireAuth roles={STAFF}><Timetable /></RequireAuth>} />
        <Route path="/timetable/:id" element={<RequireAuth roles={STAFF}><Timetable /></RequireAuth>} />
        <Route path="/progress/class" element={<RequireAuth roles={STAFF}><ClassProgress /></RequireAuth>} />
        <Route path="/progress/students/:id" element={<RequireAuth roles={STAFF}><Progress /></RequireAuth>} />
        {/* student */}
        <Route path="/my/tests" element={<RequireAuth roles={["student"]}><MyTests /></RequireAuth>} />
        <Route path="/my/tests/:id" element={<RequireAuth roles={["student"]}><TakeTest /></RequireAuth>} />
        <Route path="/my/practice" element={<RequireAuth roles={["student"]}><Practice /></RequireAuth>} />
        <Route path="/my/practice/:id" element={<RequireAuth roles={["student"]}><PracticePaper /></RequireAuth>} />
        <Route path="/my/papers" element={<RequireAuth roles={["student"]}><MyPapers /></RequireAuth>} />
        <Route path="/my/results" element={<RequireAuth roles={["student"]}><MyResults /></RequireAuth>} />
        <Route path="/my/exams" element={<RequireAuth roles={["student"]}><MyExams /></RequireAuth>} />
        <Route path="/progress" element={<RequireAuth roles={["student"]}><Progress /></RequireAuth>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
