import { lazy, Suspense, useEffect } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useMeta, useSession, fetchState } from '@/services/api/queries';
import { ApiError } from '@/services/api/client';
import { useStudio } from '@/stores/studio';
import { AppShell } from '@/components/layout/AppShell';
import { ErrorNote, Skeleton } from '@/components/ui/primitives';
import LoginPage from '@/features/preferences/LoginPage';

const HomePage = lazy(() => import('@/features/home/HomePage'));
const FinancePage = lazy(() => import('@/features/finance/FinancePage'));
const AcquisitionsPage = lazy(() => import('@/features/acquisitions/AcquisitionsPage'));
const ExplorePage = lazy(() => import('@/features/explore/ExplorePage'));
const PulsePage = lazy(() => import('@/features/price-pulse/PulsePage'));
const MorePage = lazy(() => import('@/features/preferences/MorePage'));
const PreferencesPage = lazy(() => import('@/features/preferences/PreferencesPage'));
const IntelPage = lazy(() => import('@/features/intel/IntelPage'));
const ConciergePage = lazy(() => import('@/features/concierge/ConciergePage'));
const ItineraryPage = lazy(() => import('@/features/itinerary/ItineraryPage'));
const ItinerarySharePage = lazy(() => import('@/features/itinerary/ItineraryPage').then((m) => ({ default: m.ItinerarySharePage })));

const Loading = () => <div className="mx-auto flex max-w-3xl flex-col gap-3 p-4"><Skeleton className="h-12 w-2/3" /><Skeleton className="h-40" /><Skeleton className="h-40" /></div>;

export default function App() {
  const session = useSession();
  const authed = !!session.data;
  const meta = useMeta(authed);
  const ready = useStudio((s) => s.ready);
  const hydrate = useStudio((s) => s.hydrate);
  const theme = useStudio((s) => s.prefs.theme);
  const state = useQuery({ queryKey: ['state', session.data?.user.id], enabled: authed && !!meta.data, queryFn: () => fetchState(), staleTime: Infinity, retry: false });

  useEffect(() => {
    if (session.data && meta.data && (state.data || state.isError) && !useStudio.getState().ready) hydrate(session.data.user.id, meta.data, state.data?.state ?? null);
  }, [session.data, meta.data, state.data, state.isError, hydrate]);
  useEffect(() => { document.documentElement.dataset.theme = theme; }, [theme]);

  if (session.error instanceof ApiError && session.error.status === 401) return <LoginPage />;
  if (session.error) return <div className="p-4"><ErrorNote error={session.error} onRetry={() => session.refetch()} /></div>;
  if (meta.error instanceof ApiError && meta.error.status === 401) return <LoginPage message="Your session expired. Please sign in again." />;
  if (meta.error) return <div className="p-4"><ErrorNote error={meta.error} onRetry={() => meta.refetch()} /></div>;
  if (!session.data || !meta.data || !ready) return <Loading />;

  return (
    <BrowserRouter>
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route element={<AppShell session={session.data} />}>
            <Route index element={<HomePage />} />
            <Route path="itinerary" element={<ItineraryPage />} />
            <Route path="itinerary/share" element={<ItinerarySharePage />} />
            <Route path="explore" element={<ExplorePage />} />
            <Route path="atlas" element={<Navigate to="/" replace />} />
            <Route path="journey" element={<Navigate to="/" replace />} />
            <Route path="finances" element={<FinancePage />} />
            <Route path="acquisitions" element={<AcquisitionsPage />} />
            <Route path="pulse" element={<PulsePage />} />
            <Route path="more" element={<MorePage />} />
            <Route path="more/preferences" element={<PreferencesPage />} />
            <Route path="more/intel" element={<IntelPage />} />
            <Route path="more/concierge" element={<ConciergePage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
}
