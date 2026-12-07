"""Regression tests for feed recovery. They do not call Docker or ElevenLabs."""

import sys
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import infra


class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.healthy = infra._healthy_report()

    def test_healthy_leaves_containers_alone(self):
        finding = infra.diagnose(self.healthy)
        self.assertEqual(finding["actions"], [])
        self.assertEqual(finding["kind"], "ok")

    def test_engine_down_starts_docker_only(self):
        finding = infra.diagnose(dict(self.healthy, engine=False))
        self.assertEqual(finding["actions"], ["start-docker"])
        self.assertEqual(finding["kind"], "engine")

    def test_docker_timeout_does_not_restart_containers(self):
        finding = infra.diagnose(dict(self.healthy, engine=None))
        self.assertEqual(finding["actions"], [])
        self.assertEqual(finding["kind"], "docker-timeout")
        unknown = infra.diagnose(dict(self.healthy, feed_status="unknown"))
        self.assertEqual(unknown["kind"], "docker-timeout")
        self.assertEqual(unknown["actions"], [])

    def test_stopped_or_unhealthy_feed_restarts_feed_only(self):
        stopped = infra.diagnose(dict(self.healthy, feed_status="exited", local_feed=False))
        unhealthy = infra.diagnose(dict(self.healthy, feed_health="unhealthy", local_feed=False))
        self.assertEqual(stopped["actions"], ["restart-feed"])
        self.assertEqual(unhealthy["actions"], ["restart-feed"])

    def test_feed_still_starting_is_left_alone(self):
        finding = infra.diagnose(dict(self.healthy, feed_health="starting", local_feed=False))
        self.assertEqual(finding["actions"], [])
        self.assertEqual(finding["kind"], "starting")

    def test_stopped_tunnel_restarts_tunnel_only(self):
        finding = infra.diagnose(dict(self.healthy, tunnel_status="exited"))
        self.assertEqual(finding["actions"], ["restart-tunnel"])
        self.assertEqual(finding["kind"], "tunnel")

    def test_cloudflare_error_does_not_restart_a_connected_tunnel(self):
        finding = infra.diagnose(dict(
            self.healthy, public_feed=False, public_status=530, tunnel_ready=200, internet=True,
        ))
        self.assertEqual(finding["actions"], [])
        self.assertEqual(finding["kind"], "cloudflare")

    def test_internet_outage_does_not_restart_a_connected_tunnel(self):
        finding = infra.diagnose(dict(
            self.healthy, public_feed=False, public_status=0, tunnel_ready=200, internet=False,
        ))
        self.assertEqual(finding["actions"], [])
        self.assertEqual(finding["kind"], "internet")

    def test_readiness_failure_restarts_only_when_the_internet_is_up(self):
        online = infra.diagnose(dict(
            self.healthy, tunnel_ready=503, public_feed=False, public_status=0, internet=True,
        ))
        offline = infra.diagnose(dict(
            self.healthy, tunnel_ready=503, public_feed=False, public_status=0, internet=False,
        ))
        self.assertEqual(online["actions"], ["restart-tunnel"])
        self.assertEqual(offline["actions"], [])
        self.assertEqual(offline["kind"], "internet")

    def test_missing_metrics_and_http_error_do_not_restart(self):
        finding = infra.diagnose(dict(
            self.healthy, tunnel_ready=0, public_feed=False, public_status=403,
        ))
        self.assertEqual(finding["actions"], [])
        self.assertEqual(finding["kind"], "cloudflare")

    def test_startup_grace_blocks_a_second_restart(self):
        recent = {"restarted": {infra.FEED: infra._now().isoformat()}}
        finding = infra.diagnose(dict(self.healthy, feed_status="exited", local_feed=False), recent)
        self.assertEqual(finding["actions"], [])
        self.assertEqual(finding["kind"], "starting")
        expired = {"restarted": {infra.FEED: (infra._now() - timedelta(minutes=5)).isoformat()}}
        again = infra.diagnose(dict(self.healthy, feed_status="exited", local_feed=False), expired)
        self.assertEqual(again["actions"], ["restart-feed"])

    def test_external_failure_does_not_block_production_when_the_tunnel_is_up(self):
        report = dict(self.healthy, public_feed=False, public_status=530, internet=True)
        finding = infra.diagnose(report)
        self.assertFalse(infra._blocks_production(report, finding))
        down = dict(self.healthy, engine=False)
        self.assertTrue(infra._blocks_production(down, infra.diagnose(down)))


class ProtectionTests(unittest.TestCase):
    def test_self_test_covers_lock_state_and_no_audio_stop(self):
        infra.protection_tests()

    def test_decision_suite(self):
        infra.decision_tests()


if __name__ == "__main__":
    unittest.main()
