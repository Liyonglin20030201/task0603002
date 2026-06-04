import { Routes, Route, Navigate } from 'react-router-dom';
import MainLayout from '../components/Layout/MainLayout';
import Login from '../pages/Login';
import Register from '../pages/Register';
import Dashboard from '../pages/Dashboard';
import DocumentList from '../pages/Documents/List';
import DocumentDetail from '../pages/Documents/Detail';
import DocumentEdit from '../pages/Documents/Edit';
import FilePreview from '../pages/FilePreview';
import SearchPage from '../pages/Search';
import AdminUsers from '../pages/Admin/Users';
import AdminStats from '../pages/Admin/Stats';
import ReviewQueue from '../pages/Reviews';
import KnowledgeGraph from '../pages/Graph';
import ExportImport from '../pages/Export';
import PersonalCenter from '../pages/Personal';
import Rankings from '../pages/Rankings';
import QAList from '../pages/QA';
import QuestionDetail from '../pages/QA/QuestionDetail';
import AskQuestion from '../pages/QA/AskQuestion';
import CollabEdit from '../pages/Documents/CollabEdit';
import { useAuthStore } from '../store/authStore';

function PrivateRoute({ children }: { children: React.ReactNode }) {
  const token = useAuthStore((s) => s.accessToken);
  if (!token) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

export default function AppRouter() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route
        path="/"
        element={
          <PrivateRoute>
            <MainLayout />
          </PrivateRoute>
        }
      >
        <Route index element={<Dashboard />} />
        <Route path="personal" element={<PersonalCenter />} />
        <Route path="workspace/:wsId/docs" element={<DocumentList />} />
        <Route path="workspace/:wsId/doc/:docId" element={<DocumentDetail />} />
        <Route path="workspace/:wsId/doc/:docId/edit" element={<DocumentEdit />} />
        <Route path="workspace/:wsId/doc/:docId/collab" element={<CollabEdit />} />
        <Route path="workspace/:wsId/file/:fileId/preview" element={<FilePreview />} />
        <Route path="workspace/:wsId/search" element={<SearchPage />} />
        <Route path="workspace/:wsId/reviews" element={<ReviewQueue />} />
        <Route path="workspace/:wsId/graph" element={<KnowledgeGraph />} />
        <Route path="workspace/:wsId/export-import" element={<ExportImport />} />
        <Route path="workspace/:wsId/rankings" element={<Rankings />} />
        <Route path="workspace/:wsId/qa" element={<QAList />} />
        <Route path="workspace/:wsId/qa/ask" element={<AskQuestion />} />
        <Route path="workspace/:wsId/qa/:questionId" element={<QuestionDetail />} />
        <Route path="admin/users" element={<AdminUsers />} />
        <Route path="admin/stats" element={<AdminStats />} />
      </Route>
    </Routes>
  );
}
