import unittest
from unittest.mock import Mock

from mark_science_gemini import (SCIENCE_FUNCTION_DECLARATIONS,
                                 SCIENCE_FUNCTION_NAMES,
                                 dispatch_science_function, is_science_tool)


class GeminiAdapterUnitTests(unittest.TestCase):
    def test_all_lab_tools_declared_without_arbitrary_actions(self):
        names = {x['name'] for x in SCIENCE_FUNCTION_DECLARATIONS}
        self.assertEqual(names, SCIENCE_FUNCTION_NAMES)
        self.assertEqual(len(names), 10)
        self.assertIn('lab_status', names)
        self.assertNotIn('shell_exec', names)
        self.assertTrue(is_science_tool('lab_select'))
        self.assertFalse(is_science_tool('run_python'))
        for tool in SCIENCE_FUNCTION_DECLARATIONS:
            self.assertEqual(tool['parameters']['type'], 'object')

    def test_dispatch_is_whitelisted_and_wraps_errors(self):
        fake = Mock()
        fake.call.return_value = {'browser_connected': True}
        good = dispatch_science_function('lab_status', {}, client=fake)
        self.assertEqual(good['result'], {'browser_connected': True})
        fake.call.assert_called_once_with('lab_status', {})
        bad = dispatch_science_function('run_shell', {}, client=fake)
        self.assertFalse(bad['ok'])
        fake.call.assert_called_once()
        invalid = dispatch_science_function('lab_status', 'wrong', client=fake)
        self.assertFalse(invalid['ok'])
        fake.call.side_effect = ValueError('Invalid parameter')
        failed = dispatch_science_function('lab_set_parameter',
                                           {'module':'physics', 'parameter':'gravity', 'value':999},
                                           client=fake)
        self.assertFalse(failed['ok'])
        self.assertIn('Invalid parameter', failed['error'])


if __name__ == '__main__':
    unittest.main()
