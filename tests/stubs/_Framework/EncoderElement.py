class EncoderElement:
    def __init__(self, msg_type, channel, identifier, map_mode):
        self.channel, self.identifier, self.map_mode = channel, identifier, map_mode
        self.mapping_sensitivity = 1.0
