import { Suspense, lazy } from 'react'
import { BrowserRouter as Router, Route, Routes, Navigate } from 'react-router-dom'
import { QueryClientProvider } from '@tanstack/react-query'
import { queryClientInstance } from './lib/query-client'
import { AuthProvider } from './lib/AuthContext'
import { I18nProvider } from './lib/i18n'
import ProtectedRoute from './components/ProtectedRoute'
import AppLayout from './components/layout/AppLayout'
import ProvidersLayout from './components/providers/ProvidersLayout'
import HomeLayout from './components/layout/HomeLayout'
import PageNotFound from './lib/PageNotFound'
import { Login } from './pages/Login'
import GetApp from './pages/GetApp'
import { Toaster } from './components/ui/toaster'
import DeepLinkHandler from './components/DeepLinkHandler'
import PushNotificationHandler from './components/PushNotificationHandler'

// Route-level code splitting, same pattern as the original app.
const Home = lazy(() => import('./pages/Home'))
const MyInvitations = lazy(() => import('./pages/MyInvitations'))
const MyEvent = lazy(() => import('./pages/MyEvent'))
const Events = lazy(() => import('./pages/Events'))
const CreateEvent = lazy(() => import('./pages/CreateEvent'))
const EventDetails = lazy(() => import('./pages/EventDetails'))
const Notifications = lazy(() => import('./pages/Notifications'))
const Profile = lazy(() => import('./pages/Profile'))
const InvitationPage = lazy(() => import('./pages/InvitationPage'))
const Dashboard = lazy(() => import('./pages/Dashboard'))
const Users = lazy(() => import('./pages/Users'))
const AuditLog = lazy(() => import('./pages/AuditLog'))
const ImportInvitees = lazy(() => import('./pages/ImportInvitees'))
const EventRequests = lazy(() => import('./pages/EventRequests'))
const PlannedWeddings = lazy(() => import('./pages/PlannedWeddings'))
const Invitees = lazy(() => import('./pages/Invitees'))
const Venues = lazy(() => import('./pages/Venues'))
const VenueSchedule = lazy(() => import('./pages/VenueSchedule'))
const MyVenues = lazy(() => import('./pages/MyVenues'))
const MyVenueDetail = lazy(() => import('./pages/MyVenueDetail'))
const TermsAndConditions = lazy(() => import('./pages/TermsAndConditions'))
const PrivacyPolicy = lazy(() => import('./pages/PrivacyPolicy'))
const Support = lazy(() => import('./pages/Support'))
const Faq = lazy(() => import('./pages/Faq'))
const Cities = lazy(() => import('./pages/Cities'))
const Register = lazy(() => import('./pages/Register'))
const ForgotPassword = lazy(() => import('./pages/ForgotPassword'))
const ResetPassword = lazy(() => import('./pages/ResetPassword'))
const Providers = lazy(() => import('./pages/Providers'))
const ProviderCategory = lazy(() => import('./pages/ProviderCategory'))
const ProviderDetail = lazy(() => import('./pages/ProviderDetail'))
const ManageProviders = lazy(() => import('./pages/ManageProviders'))
const MyBusiness = lazy(() => import('./pages/MyBusiness'))
const Affiliates = lazy(() => import('./pages/Affiliates'))
const MyReferrals = lazy(() => import('./pages/MyReferrals'))
const BecomePartner = lazy(() => import('./pages/BecomePartner'))
const ReferralLanding = lazy(() => import('./pages/ReferralLanding'))
const Seating = lazy(() => import('./pages/Seating'))
const SeatingPrint = lazy(() => import('./pages/SeatingPrint'))
const CheckIn = lazy(() => import('./pages/CheckIn'))
const CheckInSign = lazy(() => import('./pages/CheckInSign'))

const PageSpinner = () => (
  <div className="fixed inset-0 flex items-center justify-center bg-background">
    <div className="w-8 h-8 border-4 border-primary/20 border-t-primary rounded-full animate-spin" />
  </div>
)

function App() {
  return (
    <AuthProvider>
      <I18nProvider>
        <QueryClientProvider client={queryClientInstance}>
          <Router>
            <DeepLinkHandler />
            <PushNotificationHandler />
            <Routes>
              <Route path="/login" element={<Login />} />
              <Route path="/get" element={<GetApp />} />
              <Route
                path="/register"
                element={
                  <Suspense fallback={<PageSpinner />}>
                    <Register />
                  </Suspense>
                }
              />
              <Route
                path="/forgot-password"
                element={
                  <Suspense fallback={<PageSpinner />}>
                    <ForgotPassword />
                  </Suspense>
                }
              />
              <Route
                path="/reset-password"
                element={
                  <Suspense fallback={<PageSpinner />}>
                    <ResetPassword />
                  </Suspense>
                }
              />
              <Route
                path="/i/:token"
                element={
                  <Suspense fallback={<PageSpinner />}>
                    <InvitationPage />
                  </Suspense>
                }
              />
              {/* Public: the page behind the QR sign at the event entrance. */}
              <Route
                path="/r/:code"
                element={
                  <Suspense fallback={<PageSpinner />}>
                    <ReferralLanding />
                  </Suspense>
                }
              />
              <Route
                path="/checkin/:eventId"
                element={
                  <Suspense fallback={<PageSpinner />}>
                    <CheckIn />
                  </Suspense>
                }
              />
              <Route
                path="/terms"
                element={
                  <Suspense fallback={<PageSpinner />}>
                    <TermsAndConditions />
                  </Suspense>
                }
              />
              <Route
                path="/privacy"
                element={
                  <Suspense fallback={<PageSpinner />}>
                    <PrivacyPolicy />
                  </Suspense>
                }
              />
              {/* Public FAQ, also read by search engines and ChatGPT. */}
              <Route
                path="/faq"
                element={
                  <Suspense fallback={<PageSpinner />}>
                    <Faq />
                  </Suspense>
                }
              />
              <Route
                path="/support"
                element={
                  <Suspense fallback={<PageSpinner />}>
                    <Support />
                  </Suspense>
                }
              />

              {/* Public home page: signed-in users get it inside AppLayout,
                  visitors on its own with a login button. */}
              <Route element={<HomeLayout />}>
                <Route
                  path="/"
                  element={
                    <Suspense fallback={<PageSpinner />}>
                      <Home />
                    </Suspense>
                  }
                />
              </Route>

              {/* Public: signed-in users see these inside AppLayout, anyone
                  else in ProvidersLayout's guest shell. */}
              <Route element={<ProvidersLayout />}>
                <Route path="/providers" element={<Providers />} />
                <Route path="/providers/category/:id" element={<ProviderCategory />} />
                <Route path="/providers/:id" element={<ProviderDetail />} />
              </Route>

              <Route element={<ProtectedRoute unauthenticatedElement={<Navigate to="/login" replace />} />}>
                {/* Printables, outside AppLayout so the menu isn't printed. */}
                <Route
                  path="/events/:id/seating/print"
                  element={
                    <Suspense fallback={<PageSpinner />}>
                      <SeatingPrint />
                    </Suspense>
                  }
                />
                <Route
                  path="/events/:id/checkin-sign"
                  element={
                    <Suspense fallback={<PageSpinner />}>
                      <CheckInSign />
                    </Suspense>
                  }
                />
                <Route element={<AppLayout />}>
                  <Route
                    path="/events/:id/seating"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <Seating />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/dashboard"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <Dashboard />
                      </Suspense>
                    }
                  />
                  {/* Import lives under its event (EventDetails' «استيراد
                      مدعوين»); the old menu path leads to the events list. */}
                  <Route
                    path="/events/:id/import"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <ImportInvitees />
                      </Suspense>
                    }
                  />
                  <Route path="/import-invitees" element={<Navigate to="/events" replace />} />
                  <Route
                    path="/users"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <Users />
                      </Suspense>
                    }
                  />
                  {/* Admin/manager: the city list (pages/Cities.jsx). */}
                  <Route
                    path="/cities"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <Cities />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/audit-log"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <AuditLog />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/event-requests"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <EventRequests />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/planned-weddings"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <PlannedWeddings />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/invitees"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <Invitees />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/venues"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <Venues />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/manage-providers"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <ManageProviders />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/affiliates"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <Affiliates />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/my-referrals"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <MyReferrals />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/become-partner"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <BecomePartner />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/my-business"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <MyBusiness />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/my-invitations"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <MyInvitations />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/my-event"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <MyEvent />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/events"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <Events />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/events/new"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <CreateEvent />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/events/:id"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <EventDetails />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/venue-schedule"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <VenueSchedule />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/my-venues"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <MyVenues />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/my-venues/:id"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <MyVenueDetail />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/notifications"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <Notifications />
                      </Suspense>
                    }
                  />
                  <Route
                    path="/profile"
                    element={
                      <Suspense fallback={<PageSpinner />}>
                        <Profile />
                      </Suspense>
                    }
                  />
                </Route>
              </Route>

              <Route path="*" element={<PageNotFound />} />
            </Routes>
          </Router>
          <Toaster />
        </QueryClientProvider>
      </I18nProvider>
    </AuthProvider>
  )
}

export default App
