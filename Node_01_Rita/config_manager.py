import json
import os


class ProfileConfigManager:
    def __init__(self, filename="user_presets.json"):
        self.config_filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)

    def serialize_current_state(self, state_dictionary_data):
        """
        Dumps active user dashboard layout positions into a permanent local JSON document.
        """
        try:
            with open(self.config_filepath, "w", encoding="utf-8") as json_file:
                json.dump(state_dictionary_data, json_file, indent=4)
            return True
        except Exception as error_log:
            print(f"⚠️ [CONFIG SAVER ERROR] Failed to serialize session metrics: {error_log}")
            return False

    def deserialize_saved_state(self):
        """
        Reads local JSON logs to restore user parameters seamlessly during app initialization.
        """
        if not os.path.exists(self.config_filepath):
            return {}
        try:
            with open(self.config_filepath, "r", encoding="utf-8") as json_file:
                return json.load(json_file)
        except Exception as error_log:
            print(f"⚠️ [CONFIG LOADER ERROR] Failed to parse local storage log: {error_log}")
            return {}

    def save_named_preset(self, profile_name, payload):
        all_presets = self.deserialize_saved_state()
        if not isinstance(all_presets, dict):
            all_presets = {}
        all_presets[profile_name] = payload
        return self.serialize_current_state(all_presets)

    def get_or_create_preset(self, profile_name, default_payload):
        all_presets = self.deserialize_saved_state()
        if profile_name in all_presets and isinstance(all_presets[profile_name], dict):
            return all_presets[profile_name]
        self.save_named_preset(profile_name, default_payload)
        return default_payload