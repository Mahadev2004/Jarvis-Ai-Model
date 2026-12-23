import tempfile
from pathlib import Path
import unittest
from command_parser import parse_command
from server import save_run, list_runs, delete_run


class CommandParserTests(unittest.TestCase):
    def test_switch_lab(self):
        self.assertEqual(parse_command('open astronomy')['module'], 'astronomy')
        self.assertEqual(parse_command('switch to DNA studio')['module'], 'dna')

    def test_parameters(self):
        intent = parse_command('set gravity to 8.5', 'physics')
        self.assertEqual(intent['parameter'], 'gravity')
        self.assertEqual(intent['value'], 8.5)
        self.assertEqual(parse_command('set star mass to 1.2','astronomy')['parameter'], 'starMass')

    def test_gate(self):
        self.assertEqual(parse_command('apply hadamard','quantum')['gate'], 'H')
        self.assertEqual(parse_command('measure qubit','quantum')['action'], 'measure')

    def test_unrecognized(self):
        self.assertEqual(parse_command('delete all files')['action'], 'unrecognized')


class PersistenceTests(unittest.TestCase):
    def test_save_list_delete(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'runs.db'
            row = save_run({"module": "physics", "name": "Test 1", "parameters": {"gravity": 9.81}, "metrics": {"energy": -12}, "notes": "Hello"}, file)
            self.assertGreater(row['id'],0)
            rows=list_runs(db_path=file)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['parameters']['gravity'],9.81)
            self.assertTrue(delete_run(row['id'], file))
            self.assertEqual(list_runs(db_path=file),[])

    def test_invalid_module(self):
        with self.assertRaises(ValueError):
            save_run({'module':'run_script','parameters':{},'metrics':{}})

if __name__=='__main__':
    unittest.main()
