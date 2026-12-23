from pathlib import Path
import unittest


class MigrationSecurityTests(unittest.TestCase):
    def test_authenticated_users_cannot_update_profiles(self):
        migration = (
            Path(__file__).parents[1]
            / "supabase"
            / "migrations"
            / "20261223000002_lockdown_profile_updates.sql"
        ).read_text(encoding="utf-8").lower()
        self.assertIn("revoke update on table imt.profiles from authenticated", migration)
        self.assertIn("drop policy if exists profiles_member_update on imt.profiles", migration)


if __name__ == "__main__":
    unittest.main()
