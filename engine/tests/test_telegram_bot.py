import unittest
import re
from s3ntinel.alerts.telegram_bot import InteractiveTelegramBot


class TestInteractiveTelegramBot(unittest.TestCase):
    def test_address_regex_matcher(self):
        pattern = r"^(0x[a-fA-F0-9]{40}|[1-9A-HJ-NP-Za-km-z]{32,44})$"

        # Valid Solana Mint Address (BONK)
        bonk = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
        self.assertTrue(bool(re.match(pattern, bonk)))

        # Valid EVM Contract Address
        evm = "0x6B175474E89094C44Da98b954EedeAC495271d0F"
        self.assertTrue(bool(re.match(pattern, evm)))

        # Invalid regular chat text
        text = "Hello S3ntinel bot how are you?"
        self.assertFalse(bool(re.match(pattern, text)))

    def test_bot_initialization(self):
        bot = InteractiveTelegramBot(token="mock_token", chat_id="123456789")
        self.assertEqual(bot.token, "mock_token")
        self.assertEqual(bot.allowed_chat_id, "123456789")


if __name__ == "__main__":
    unittest.main()
