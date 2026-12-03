-- =============================================================================
-- AI VALET PRO - SUPABASE POSTGRESQL SCHEMA HARDENING & ROW LEVEL SECURITY (RLS)
-- =============================================================================
-- Enforces SINGLE Super Admin (Smriti Saxena: smritisaxena2007@gmail.com)
-- and strict role isolation across all Valet Pro tables.

-- 1. Enforce at most ONE Super Admin ('super_admin' / 'admin') account
DROP INDEX IF EXISTS uq_single_super_admin_role;
CREATE UNIQUE INDEX IF NOT EXISTS uq_single_super_admin_role
    ON public.users (is_super_admin)
    WHERE is_super_admin = TRUE;

-- 2. Useful Operational Indexes
CREATE INDEX IF NOT EXISTS idx_valet_tickets_status_created ON public.valet_tickets (status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_valet_tickets_public_token ON public.valet_tickets (public_access_token);
CREATE INDEX IF NOT EXISTS idx_payments_status_paid_at ON public.payments (payment_status, paid_at DESC);
CREATE INDEX IF NOT EXISTS idx_gps_tracking_ticket_recorded ON public.gps_tracking (ticket_id, recorded_at DESC);
CREATE INDEX IF NOT EXISTS idx_security_alerts_status_created ON public.security_alerts (status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_activity_logs_emp_created ON public.activity_logs (employee_id, created_at DESC);

-- 3. Enable Row Level Security (RLS) on ALL platform tables
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.valet_staff ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vehicles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.parking_zones ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.parking_floors ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.parking_slots ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.valet_tickets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vehicle_inspections ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vehicle_images ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.damage_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.damage_comparison_reports ENABLE ROW LEVEL SECURITY;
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

-- 4. Helper function verifying exact Super Admin identity + active valet employee status
CREATE OR REPLACE FUNCTION public.current_app_role()
RETURNS TEXT
LANGUAGE sql
STABLE
SECURITY DEFINER
AS $$
  SELECT COALESCE(
    (
      SELECT CASE
        WHEN u.role IN ('super_admin', 'admin')
             AND u.is_super_admin = TRUE
             AND lower(u.email) = 'smritisaxena2007@gmail.com'
        THEN 'super_admin'
        WHEN u.role = 'valet_staff'
             AND u.is_active = TRUE
             AND COALESCE(u.account_status, 'active') = 'active'
        THEN 'valet_staff'
        ELSE 'blocked'
      END
      FROM public.users u
      WHERE lower(u.email) = lower(COALESCE(auth.jwt() ->> 'email', ''))
      LIMIT 1
    ),
    'anon'
  );
$$;

-- 5. Strictly Super Admin Only Policies (Smriti Saxena ONLY)
DROP POLICY IF EXISTS super_admin_only_payments ON public.payments;
CREATE POLICY super_admin_only_payments ON public.payments
  FOR ALL TO authenticated
  USING (public.current_app_role() = 'super_admin')
  WITH CHECK (public.current_app_role() = 'super_admin');

DROP POLICY IF EXISTS super_admin_only_activity_logs ON public.activity_logs;
CREATE POLICY super_admin_only_activity_logs ON public.activity_logs
  FOR ALL TO authenticated
  USING (public.current_app_role() = 'super_admin')
  WITH CHECK (public.current_app_role() = 'super_admin');

DROP POLICY IF EXISTS super_admin_only_security_settings ON public.security_settings;
CREATE POLICY super_admin_only_security_settings ON public.security_settings
  FOR ALL TO authenticated
  USING (public.current_app_role() = 'super_admin')
  WITH CHECK (public.current_app_role() = 'super_admin');

DROP POLICY IF EXISTS super_admin_only_backups ON public.archived_demo_backups;
CREATE POLICY super_admin_only_backups ON public.archived_demo_backups
  FOR ALL TO authenticated
  USING (public.current_app_role() = 'super_admin')
  WITH CHECK (public.current_app_role() = 'super_admin');

-- 6. Profiles / Valet Staff Directory (Super Admin full control; staff sees own active row only)
DROP POLICY IF EXISTS staff_select_self_or_super_admin ON public.valet_staff;
CREATE POLICY staff_select_self_or_super_admin ON public.valet_staff
  FOR SELECT TO authenticated
  USING (
    public.current_app_role() = 'super_admin'
    OR (
      public.current_app_role() = 'valet_staff'
      AND EXISTS (
        SELECT 1 FROM public.users u
        WHERE u.id = valet_staff.user_id
          AND lower(u.email) = lower(COALESCE(auth.jwt() ->> 'email', ''))
      )
    )
  );

DROP POLICY IF EXISTS super_admin_manage_staff ON public.valet_staff;
CREATE POLICY super_admin_manage_staff ON public.valet_staff
  FOR ALL TO authenticated
  USING (public.current_app_role() = 'super_admin')
  WITH CHECK (public.current_app_role() = 'super_admin');

-- 7. Operational Tables (Active Valet Staff & Super Admin only)
DROP POLICY IF EXISTS ops_access_vehicles ON public.vehicles;
CREATE POLICY ops_access_vehicles ON public.vehicles
  FOR ALL TO authenticated
  USING (public.current_app_role() IN ('super_admin', 'valet_staff'))
  WITH CHECK (public.current_app_role() IN ('super_admin', 'valet_staff'));

DROP POLICY IF EXISTS ops_access_tickets ON public.valet_tickets;
CREATE POLICY ops_access_tickets ON public.valet_tickets
  FOR ALL TO authenticated
  USING (public.current_app_role() IN ('super_admin', 'valet_staff'))
  WITH CHECK (public.current_app_role() IN ('super_admin', 'valet_staff'));

DROP POLICY IF EXISTS ops_access_vehicle_inspections ON public.vehicle_inspections;
CREATE POLICY ops_access_vehicle_inspections ON public.vehicle_inspections
  FOR ALL TO authenticated
  USING (public.current_app_role() IN ('super_admin', 'valet_staff'))
  WITH CHECK (public.current_app_role() IN ('super_admin', 'valet_staff'));

DROP POLICY IF EXISTS ops_access_images ON public.vehicle_images;
CREATE POLICY ops_access_images ON public.vehicle_images
  FOR ALL TO authenticated
  USING (public.current_app_role() IN ('super_admin', 'valet_staff'))
  WITH CHECK (public.current_app_role() IN ('super_admin', 'valet_staff'));

DROP POLICY IF EXISTS ops_access_comparison_reports ON public.damage_comparison_reports;
CREATE POLICY ops_access_comparison_reports ON public.damage_comparison_reports
  FOR ALL TO authenticated
  USING (public.current_app_role() IN ('super_admin', 'valet_staff'))
  WITH CHECK (public.current_app_role() IN ('super_admin', 'valet_staff'));

DROP POLICY IF EXISTS ops_access_gps ON public.gps_tracking;
CREATE POLICY ops_access_gps ON public.gps_tracking
  FOR ALL TO authenticated
  USING (public.current_app_role() IN ('super_admin', 'valet_staff'))
  WITH CHECK (public.current_app_role() IN ('super_admin', 'valet_staff'));

DROP POLICY IF EXISTS super_admin_manage_alerts ON public.security_alerts;
CREATE POLICY super_admin_manage_alerts ON public.security_alerts
  FOR ALL TO authenticated
  USING (public.current_app_role() = 'super_admin')
  WITH CHECK (public.current_app_role() = 'super_admin');

-- 8. OTP Hashes are strictly blocked from PostgREST client roles; Handovers & Retrievals follow ops RLS
CREATE INDEX IF NOT EXISTS idx_otp_verifications_ticket_status ON public.otp_verifications (ticket_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_handover_records_ticket ON public.handover_records (ticket_id, handover_time DESC);

DROP POLICY IF EXISTS ops_access_retrieval_requests ON public.retrieval_requests;
CREATE POLICY ops_access_retrieval_requests ON public.retrieval_requests
  FOR ALL TO authenticated
  USING (public.current_app_role() IN ('super_admin', 'valet_staff'))
  WITH CHECK (public.current_app_role() IN ('super_admin', 'valet_staff'));

DROP POLICY IF EXISTS ops_access_handovers ON public.handover_records;
CREATE POLICY ops_access_handovers ON public.handover_records
  FOR ALL TO authenticated
  USING (public.current_app_role() IN ('super_admin', 'valet_staff'))
  WITH CHECK (public.current_app_role() IN ('super_admin', 'valet_staff'));

DROP POLICY IF EXISTS deny_client_otp_access ON public.otp_verifications;
CREATE POLICY deny_client_otp_access ON public.otp_verifications
  FOR ALL TO authenticated
  USING (FALSE)
  WITH CHECK (FALSE);
