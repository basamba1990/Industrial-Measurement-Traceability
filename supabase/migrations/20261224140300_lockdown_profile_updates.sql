-- Security hardening: profile membership, role and activation state are
-- provisioned administratively. Any authenticated org member must not be able
-- to change another profile (or promote/deactivate their own account).
revoke update on table imt.profiles from authenticated;
drop policy if exists profiles_member_update on imt.profiles;
