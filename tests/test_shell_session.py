import tempfile
import unittest
from pathlib import Path

from neuralrot.shell_session import (
    ENTRIES, HOME, OBJECTIVES, OUTPUT_LIMIT, SimulatedShell, parse_command, prompt, type_command, valid_scene,
    valid_state,
)


class ShellTests(unittest.TestCase):
    def test_relative_paths_prompt_and_silent_success(self):
        shell = SimulatedShell()
        before = shell.cwd
        self.assertEqual(prompt(before), "r00t@blackbox:~$ ")
        self.assertIn("No such file or directory", shell.run("cd /internet"))
        self.assertEqual(shell.cwd, before)
        self.assertEqual(shell.run("mkdir -p internet/scripts"), "")
        self.assertEqual(shell.run("cd internet/scripts"), "")
        self.assertEqual(prompt(shell.cwd), "r00t@blackbox:~/internet/scripts$ ")
        self.assertEqual(shell.run("pwd"), HOME + "/internet/scripts")
        self.assertEqual(shell.run("touch empty.py"), "")
        self.assertEqual(shell.run("cat empty.py"), "")
        self.assertEqual(shell.run("python3 empty.py"), "")
        self.assertIn("Not a directory", shell.run("cd empty.py"))
        self.assertEqual(shell.run("cd .."), "")
        self.assertEqual(shell.run("ls"), "scripts")
        self.assertIn("4.0K", shell.run("ls -lhd scripts"))

    def test_write_read_permissions_and_resume(self):
        shell = SimulatedShell()
        self.assertEqual(shell.run("echo access granted > ~/access.txt"), "")
        self.assertEqual(shell.run("cat ~/access.txt"), "access granted")
        self.assertIn("SyntaxError", shell.run("python3 ~/access.txt"))
        self.assertEqual(shell.run("chmod 000 ~/access.txt"), "")
        self.assertIn("Permission denied", shell.run("echo no > ~/access.txt"))
        self.assertIn("Permission denied", shell.run("cat ~/access.txt"))
        restored = SimulatedShell(shell.snapshot())
        self.assertEqual(restored.run("chmod 644 ~/access.txt"), "")
        self.assertEqual(restored.run("cat ~/access.txt"), "access granted")
        self.assertIn("Permission denied", restored.run("cd /root"))
        self.assertEqual(restored.cwd, HOME)
        self.assertIn("Permission denied", restored.run("cat /root/password"))
        self.assertEqual(restored.run("cat /etc/hostname"), "blackbox")

    def test_package_errors_and_success_use_one_state(self):
        shell = SimulatedShell()
        self.assertIn("Unable to locate package skill", shell.run("sudo apt install skill"))
        self.assertIn("dpkg frontend lock", shell.run("apt install tree"))
        self.assertFalse(shell.tree)
        self.assertIn("Setting up tree", shell.run("sudo apt install tree"))
        self.assertTrue(shell.tree)
        self.assertIn("0 newly installed", shell.run("sudo apt install tree"))
        self.assertIn("directories", shell.run("tree"))

    def test_compiler_errors_name_the_input_file(self):
        shell = SimulatedShell()
        for command in ("gcc -o main missing.c", "gcc missing.c -o main"):
            self.assertIn("missing.c: No such file or directory", shell.run(command))
        shell.run("touch empty.c")
        self.assertIn("undefined reference to `main'", shell.run("gcc -o main empty.c"))
        self.assertIn("No such file", shell.run("ls main"))

    def test_paths_never_reach_host_and_commands_stay_data(self):
        with tempfile.TemporaryDirectory() as temp:
            real = Path(temp) / "sentinel.txt"
            real.write_text("actual host sentinel\n")
            shell = SimulatedShell()
            self.assertIn("No such file", shell.run(f"cat {real}"))
            self.assertEqual(shell.run(f"mkdir -p {temp}"), "")
            self.assertEqual(shell.run(f"echo virtual > {real}"), "")
            self.assertEqual(shell.run(f"cat {real}"), "virtual")
            self.assertEqual(real.read_text(), "actual host sentinel\n")
        for value in ("ssh somewhere", "sudo apt install nmap", "echo x && pwd", "ls; pwd", "ls\npwd",
                      "python3 -c print", "echo $(pwd)", "sudo bash", "curl https://localhost",
                      "echo hi > /tmp/x > /tmp/y", "cat 192.0.2.1", "[Mistyped to create an empty file]"):
            self.assertEqual(parse_command(value)[0], "", value)
        self.assertEqual(parse_command("cd ~/Downloads\x1b[31m")[0], "cd ~/Downloads")
        self.assertEqual(shell.run("# wtf"), "")

    def test_all_objectives_and_full_directory_fit_in_a_tape(self):
        shell = SimulatedShell()
        for _, commands in OBJECTIVES:
            for command in commands:
                start = shell.cwd
                output = shell.run(command)
                shell.recent.append((command, output.split("\n", 1)[0][:150]))
                self.assertTrue(valid_scene({"before": start, "after": shell.cwd, "output": output}, shell.snapshot(), command))
        shell = SimulatedShell()
        for i in range(90):
            shell.run(f"touch long-name-{i:03d}-" + "x" * 50)
        self.assertEqual(len(shell.entries), ENTRIES)
        self.assertTrue(valid_state(shell.snapshot()))
        output = shell.run("ls -la")
        self.assertLess(len(output), OUTPUT_LIMIT)
        self.assertIn("No space left on device", shell.run("touch too-late"))

    def test_typing_pause_can_erase_a_transient_typo(self):
        class View:
            interactive = True
            interval = 0.04

            def __init__(self):
                self.targets = []

            def target(self, value):
                self.targets.append(value)

            def drain(self):
                pass

            def wait(self, duration):
                pass

        class Paused:
            def uniform(self, low, high):
                return low

            def random(self):
                return 0

            def randrange(self, low, high):
                return 4

            def choice(self, text):
                return text[0]

        view = View()
        type_command(view, "mkdir internet", Paused())
        self.assertEqual(view.targets, ["mkdij", "mkdi", "mkdir internet"])
        self.assertEqual(view.interval, 0.04)
