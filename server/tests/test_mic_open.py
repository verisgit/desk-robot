"""The computer's microphone is only held open while it's the one being listened to. It used to be opened at
start and kept open even with the robot's mic in use: a Bluetooth headset then sits in call mode all day (flat
battery, phone-call sound quality) for audio nobody uses. No audio devices and no models: stand-ins for both."""

import sys
import types
import unittest
from unittest import mock

from brain import ears as ears_mod


class FakeStream:
    open_now = []

    def __init__(self, device=None, **kwargs):
        if device is not None and device not in FakeSD.plugged_in:
            raise ValueError(f"No input device matching {device!r}")
        self.device = device or "Headset"

    def start(self):
        FakeStream.open_now.append(self)

    def stop(self):
        pass

    def close(self):
        if self in FakeStream.open_now:
            FakeStream.open_now.remove(self)


class FakeSD(types.ModuleType):
    plugged_in = {"Headset"}
    InputStream = FakeStream

    @staticmethod
    def query_devices(device=None, kind=None):
        if device is not None and device not in FakeSD.plugged_in:
            raise ValueError(f"No input device matching {device!r}")
        return {"name": device or "Headset", "max_input_channels": 1}

    @staticmethod
    def _terminate():
        pass

    @staticmethod
    def _initialize():
        pass


class MicOpenTests(unittest.TestCase):
    def setUp(self):
        FakeStream.open_now = []
        FakeSD.plugged_in = {"Headset"}
        patchers = [mock.patch.dict(sys.modules, {"sounddevice": FakeSD("sounddevice")})]
        patchers += [mock.patch.object(ears_mod, name) for name in ("SileroVAD", "SmartTurn", "Transcriber", "Segmenter")]
        for p in patchers:
            p.start()
            self.addCleanup(p.stop)

    def ears(self, **kwargs):
        e = ears_mod.Ears(on_utterance=lambda *a: None, **kwargs)
        e._run = lambda: None      # no worker loop needed here
        self.addCleanup(e.stop)
        return e

    def test_listening_through_the_robot_leaves_the_computer_mic_closed(self):
        e = self.ears(source="robot")
        e.start()
        self.assertEqual(FakeStream.open_now, [])
        self.assertFalse(e.has_mac_mic)
        self.assertIsNone(e.mac_error)

    def test_it_opens_when_the_computer_is_listened_to_and_closes_after(self):
        e = self.ears(source="robot")
        e.start()
        e.set_source("mac")          # the robot dropped off (auto), or the dashboard chose the computer
        self.assertEqual(len(FakeStream.open_now), 1)
        self.assertEqual(e.device_name, "Headset")
        e.set_source("robot")        # and it's back
        self.assertEqual(FakeStream.open_now, [])

    def test_starting_on_the_computer_opens_it(self):
        e = self.ears()
        e.start()
        self.assertEqual(len(FakeStream.open_now), 1)

    def test_changing_the_input_while_on_the_robot_opens_nothing(self):
        e = self.ears(source="robot")
        e.start()
        e.set_device("Headset")
        self.assertEqual(FakeStream.open_now, [])
        self.assertIsNone(e.device_missing)

    def test_an_unplugged_input_is_still_noticed_while_on_the_robot(self):
        # main.py treats "computer" as "auto" while the chosen input is missing, and looks again every 10 s
        e = self.ears(source="robot", device="Scarlett")
        e.start()
        self.assertEqual(e.device_missing, "Scarlett")
        self.assertEqual(FakeStream.open_now, [])
        FakeSD.plugged_in.add("Scarlett")
        e.set_device("Scarlett")
        self.assertIsNone(e.device_missing)
        self.assertEqual(FakeStream.open_now, [])


if __name__ == "__main__":
    unittest.main()
