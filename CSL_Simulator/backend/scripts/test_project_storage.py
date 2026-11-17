"""Storage-only regression; never starts the solver."""
import os
from pathlib import Path
import shutil
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import project_storage as storage
from app.simulator.corrected_service import CorrectedService
from app.simulator.simulation_service import SimulationService


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.root = Path.home() / 'OpenWAM-data/operations/storage_20261117/storage_fixture'
        self.env = patch.dict(os.environ, {'OPENWAM_DATA_ROOT': str(self.root)}, clear=False)
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_shared_root_and_corrected_registry_across_checkouts(self):
        a = CorrectedService('C:/checkout-a/OpenWAM')
        b = CorrectedService('C:/checkout-b/OpenWAM')
        self.assertEqual(a.home, b.home)
        self.assertTrue(a.home.is_relative_to(self.root.resolve()))
        s = SimulationService('unused-data', 'C:/checkout-a/OpenWAM/CSL_Simulator')
        self.assertTrue(Path(s.output_dir).is_relative_to(self.root.resolve()))
        self.assertEqual(s.repo_root, 'C:/checkout-a/OpenWAM')
        from app.simulator.optimization_service import OptimizationService
        from app.simulator.calibration_service import CalibrationService
        self.assertEqual(OptimizationService('unused', 'unused', s).simulator_dir, s.output_dir)
        self.assertTrue(Path(CalibrationService().simulator_dir).is_relative_to(self.root.resolve()))

    def test_escape_and_other_project_rejected(self):
        with self.assertRaises(ValueError): storage.project_dir('..', 'other-project')
        with patch.dict(os.environ, {'OPENWAM_CACHE_DIR': str(Path.home()/'other-project')}):
            with self.assertRaises(ValueError): storage.cache_dir()
        other = self.root / 'other'; other.mkdir(exist_ok=True)
        (other/'.openwam-storage.json').write_text('{"project":"different"}')
        with patch.dict(os.environ, {'OPENWAM_DATA_ROOT':str(other)}):
            with self.assertRaises(ValueError): storage.data_root()

    def test_low_space_prevents_new_solver_and_cache(self):
        fake = shutil._ntuple_diskusage(100, 99, 1)
        with patch.object(storage.shutil, 'disk_usage', return_value=fake):
            with self.assertRaises(OSError): storage.ensure_headroom()
            self.assertFalse(storage.cache_write_allowed(storage.cache_dir(), 10))

    def test_cache_size_cap(self):
        self.assertFalse(storage.cache_write_allowed(storage.cache_dir(), 1024**3 + 1))

    def test_output_location_preserves_generated_input(self):
        from app.models import SimConfig
        from app.simulator.wam_generator import WAMGenerator
        first = storage.project_dir('input_equivalence', 'first')
        second = storage.project_dir('input_equivalence', 'second')
        a = WAMGenerator(SimConfig(), str(first)).generate()
        b = WAMGenerator(SimConfig(), str(second)).generate()
        self.assertEqual(a, b)
        for name in ('intake.vlv', 'exhaust.vlv'):
            self.assertEqual((first/name).read_bytes(), (second/name).read_bytes())


if __name__ == '__main__': unittest.main()
