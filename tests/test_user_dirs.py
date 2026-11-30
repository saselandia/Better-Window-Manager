import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('user_dirs', ROOT/'config/hypr/scripts/bwm-user-dirs.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class UserDirsTest(unittest.TestCase):
    def test_only_missing_existing_roles_are_proposed(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            for name in ('Documents', 'Downloads', 'Pictures'): (home/name).mkdir()
            config = home/'user-dirs.dirs'
            text = '# Keep comments\nXDG_DOCUMENTS_DIR="$HOME/Custom"\nXDG_PICTURES_DIR="$HOME"\n'
            config.write_text(text)
            result = module.missing_roles(config, home, 'DOCUMENTS=Documents\nDOWNLOAD=Downloads\nPICTURES=Pictures\nMUSIC=Music\n')
            self.assertEqual(result, {'DOWNLOAD': str(home/'Downloads')})
            self.assertEqual(config.read_text(), text)
            self.assertFalse((home/'Music').exists())

    def test_symlinks_preserved_and_unsafe_defaults_ignored(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home/'real').mkdir(); (home/'Downloads').symlink_to(home/'real')
            result = module.missing_roles(home/'missing', home, 'DOWNLOAD="Downloads"\nBAD=../escape\nABS=/tmp\nEVAL=$(bad)\nBROKEN="unterminated\n')
            self.assertEqual(result, {'DOWNLOAD': str(home/'Downloads')})
