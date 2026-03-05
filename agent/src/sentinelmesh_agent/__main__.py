# -*- coding: utf-8 -*-
"""
Punto de entrada del agente.
"""

import asyncio
import sys

from sentinelmesh_agent.agent import main

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nInterrupted by user")
        sys.exit(0)
