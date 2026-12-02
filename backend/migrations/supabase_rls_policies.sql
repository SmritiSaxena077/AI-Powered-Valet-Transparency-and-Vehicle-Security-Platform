-- =============================================================================
-- AI VALET PRO - SUPABASE POSTGRESQL SCHEMA HARDENING & ROW LEVEL SECURITY (RLS)
-- =============================================================================
-- Run in Supabase SQL Editor or via migration runner.
-- FastAPI connects using the privileged PostgreSQL role (postgres / service role),
-- while Supabase anon / authenticated PostgREST clients are strictly governed by RLS.

-- 1. Enforce at most ONE Super Admin ('admin') account
CREATE UNIQUE INDEX IF NOT EXISTS uq_single_super_admin_role
    ON public.users (role)
    WHERE role = 'admin';

-- 2. Useful Operational Indexes
CREATE INDEX IF NOT EXISTS idx_valet_tickets_status_created ON public.valet_tickets (status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_valet_tickets_public_token ON public.valet_tickets (public_access_token);
CREATE INDEX IF NOT EXISTS idx_payments_status_paid_at ON public.payments (payment_status, paid_at DESC);
CREATE INDEX IF NOT EXISTS idx_gps_tracking_ticket_recorded ON public.gps_tracking (ticket_id, recorded_at DESC);
CREATE INDEX IF NOT EXISTS idx_security_alerts_status_created ON public.security_alerts (status, created_at DESC);

-- 3. Enable Row Level Security (RLS) on ALL platform tables
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.valet_staff ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vehicles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.parking_zones ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.parking_floors ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.parking_slots ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.valet_tickets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vehicle_images ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.damage_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.gps_tracking ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.security_alerts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.retrieval_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.handover_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.message_delivery_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.prediction_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.activity_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.otp_verifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.gps_devices ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.security_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.archived_demo_backups ENABLE ROW LEVEL SECURITY;

-- 4. Helper function to extract authenticated email/role cleanly from Supabase JWT
CREATE OR REPLACE FUNCTION public.current_app_role()
RETURNS TEXT
LANGUAGE sql
STABLE
SECURITY DEFINER
AS $$
  SELECT COALESCE(
    (SELECT u.role FROM public.users u WHERE lower(u.email) = lower(COALESCE(auth.jwt() ->> 'email', '')) AND u.is_active = TRUE LIMIT 1),
    'anon'
  );
$$;

-- 5. Management-Only Tables (Strictly Super Admin only; zero Valet Staff or anon access)
DROP POLICY IF EXISTS admin_only_payments ON public.payments;
CREATE POLICY admin_only_payments ON public.payments
  FOR ALL TO authenticated
  USING (public.current_app_role() = 'admin')
  WITH CHECK (public.current_app_role() = 'admin');

DROP POLICY IF EXISTS admin_only_activity_logs ON public.activity_logs;
CREATE POLICY admin_only_activity_logs ON public.activity_logs
  FOR ALL TO authenticated
  USING (public.current_app_role() = 'admin')
  WITH CHECK (public.current_app_role() = 'admin');

DROP POLICY IF EXISTS admin_only_security_settings ON public.security_settings;
CREATE POLICY admin_only_security_settings ON public.security_settings
  FOR ALL TO authenticated
  USING (public.current_app_role() = 'admin')
  WITH CHECK (public.current_app_role() = 'admin');

DROP POLICY IF EXISTS admin_only_backups ON public.archived_demo_backups;
CREATE POLICY admin_only_backups ON public.archived_demo_backups
  FOR ALL TO authenticated
  USING (public.current_app_role() = 'admin')
  WITH CHECK (public.current_app_role() = 'admin');

-- 6. Staff Profiles (Admin manages all; Valet Staff sees only own record via email match)
DROP POLICY IF EXISTS staff_select_self_or_admin ON public.valet_staff;
CREATE POLICY staff_select_self_or_admin ON public.valet_staff
  FOR SELECT TO authenticated
  USING (
    public.current_app_role() = 'admin'
    OR EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = valet_staff.user_id
        AND lower(u.email) = lower(COALESCE(auth.jwt() ->> 'email', ''))
        AND u.is_active = TRUE
    )
  );

DROP POLICY IF EXISTS admin_manage_staff ON public.valet_staff;
CREATE POLICY admin_manage_staff ON public.valet_staff
  FOR ALL TO authenticated
  USING (public.current_app_role() = 'admin')
  WITH CHECK (public.current_app_role() = 'admin');

-- 7. Operational Valet Tables (Authenticated Valet Staff & Super Admin only; zero anon access)
DROP POLICY IF EXISTS ops_access_vehicles ON public.vehicles;
CREATE POLICY ops_access_vehicles ON public.vehicles
  FOR ALL TO authenticated
  USING (public.current_app_role() IN ('admin', 'valet_staff'))
  WITH CHECK (public.current_app_role() IN ('admin', 'valet_staff'));

DROP POLICY IF EXISTS ops_access_tickets ON public.valet_tickets;
CREATE POLICY ops_access_tickets ON public.valet_tickets
  FOR ALL TO authenticated
  USING (public.current_app_role() IN ('admin', 'valet_staff'))
  WITH CHECK (public.current_app_role() IN ('admin', 'valet_staff'));

DROP POLICY IF EXISTS ops_access_images ON public.vehicle_images;
CREATE POLICY ops_access_images ON public.vehicle_images
  FOR ALL TO authenticated
  USING (public.current_app_role() IN ('admin', 'valet_staff'))
  WITH CHECK (public.current_app_role() IN ('admin', 'valet_staff'));

DROP POLICY IF EXISTS ops_access_gps ON public.gps_tracking;
CREATE POLICY ops_access_gps ON public.gps_tracking
  FOR ALL TO authenticated
  USING (public.current_app_role() IN ('admin', 'valet_staff'))
  WITH CHECK (public.current_app_role() IN ('admin', 'valet_staff'));

DROP POLICY IF EXISTS ops_access_alerts ON public.security_alerts;
CREATE POLICY ops_access_alerts ON public.security_alerts
  FOR SELECT TO authenticated
  USING (public.current_app_role() IN ('admin', 'valet_staff'));

DROP POLICY IF EXISTS admin_resolve_alerts ON public.security_alerts;
CREATE POLICY admin_resolve_alerts ON public.security_alerts
  FOR UPDATE TO authenticated
  USING (public.current_app_role() = 'admin')
  WITH CHECK (public.current_app_role() = 'admin');

-- 8. OTP hashes are never readable via PostgREST client roles (backend FastAPI handles OTP only)
DROP POLICY IF EXISTS deny_client_otp_access ON public.otp_verifications;
CREATE POLICY deny_client_otp_access ON public.otp_verifications
  FOR ALL TO authenticated
  USING (FALSE)
  WITH CHECK (FALSE);
