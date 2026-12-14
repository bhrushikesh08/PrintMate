import argparse
import platform
import time

from agent.config import AgentConfig
from agent.service import PrintMateAgentService
from communication.client import BackendClient
from printing.base import PrinterProvider
from printing.mock_provider import MockPrinterProvider


def build_printer_provider(use_mock: bool = False) -> PrinterProvider:
    if use_mock or platform.system() != "Windows":
        return MockPrinterProvider()
    from printing.windows_provider import WindowsPrinterProvider

    return WindowsPrinterProvider()


def main() -> None:
    parser = argparse.ArgumentParser(description="PrintMate Windows Desktop Agent")
    parser.add_argument("--headless", action="store_true", help="Run without Tkinter GUI")
    parser.add_argument(
        "--mock-printer",
        action="store_true",
        help="Use mocked printer provider instead of Windows Print Spooler",
    )
    args = parser.parse_args()

    config = AgentConfig()
    client = BackendClient(config)
    provider = build_printer_provider(use_mock=args.mock_printer)
    service = PrintMateAgentService(config=config, client=client, printer_provider=provider)

    if args.headless:
        service.start()
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            service.stop()
    else:
        from ui.app import PrintMateDesktopUI

        ui = PrintMateDesktopUI(service)
        ui.run()


if __name__ == "__main__":
    main()
