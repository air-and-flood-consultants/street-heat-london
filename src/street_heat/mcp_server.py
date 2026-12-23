"""An MCP server, so an AI assistant can ask the same three questions: street-heat-mcp"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import __version__, tool

server = MCPServer(
    "street-heat-london",
    version=__version__,
    instructions="Summer heat in London neighbourhoods from open satellite and census data. Day heat is ground temperature, not air "
    "temperature: say so. Day and night maps point to different places, so give both. Never guess a postcode or a location.",
)


def _ask(question, *args) -> dict:
    """Pass the reason on, so the assistant can put it right instead of guessing."""
    try:
        return question(*args)
    except tool.NotFound as e:
        raise ToolError(str(e)) from e


@server.tool()
def neighbourhood_heat(query: str) -> dict:
    """Day heat, night warmth, tree cover, who lives there and how firm a priority it is, for one London neighbourhood by postcode or census name."""
    return _ask(tool.area, query)


@server.tool()
def borough_heat_priorities(borough: str, top: int = 10) -> dict:
    """The neighbourhoods in a London borough that come first for heat, and for how many ways of weighing the evidence."""
    return _ask(tool.borough, borough, top)


@server.tool()
def place_heat(x: float, y: float, trees: float = 10) -> dict:
    """Day heat and ground cover in the 100 m square at a spot in London (easting and northing, or latitude and longitude), and the effect of more trees."""
    return _ask(tool.place, x, y, trees)


def main():
    server.run()


if __name__ == "__main__":
    main()
