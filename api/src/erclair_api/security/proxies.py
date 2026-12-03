"""Which proxies are believed about the client's address (`X-Forwarded-For`)."""

from ipaddress import IPv4Address, IPv4Network, IPv6Address, IPv6Network, ip_address, ip_network

Networks = tuple[IPv4Network | IPv6Network, ...]


def parse_networks(value: str) -> Networks:
    """A comma-separated list of IP addresses and CIDR ranges. Raises ValueError on anything else,
    a range with host bits set included (`10.0.0.5/8` is more likely a typo than 10.0.0.0/8)."""
    return tuple(ip_network(part.strip()) for part in value.split(",") if part.strip())


def _address(text: str | None) -> IPv4Address | IPv6Address | None:
    try:
        address = ip_address((text or "").strip())
    except ValueError:
        return None
    # A dual-stack socket reports an IPv4 peer as `::ffff:a.b.c.d`
    return getattr(address, "ipv4_mapped", None) or address


def client_address(peer: str | None, forwarded_for: str, trusted: Networks) -> str | None:
    """The client's address. `X-Forwarded-For` is read only when the connection comes from a trusted
    proxy, from the right (the nearest hop), up to the first address that is not one: what is further
    left may have been written by the client. An entry that is not an address ends the walk."""
    client = _address(peer)
    if client is None:
        return peer or None
    for entry in reversed(forwarded_for.split(",")):
        if not any(client in network for network in trusted):
            break
        hop = _address(entry)
        if hop is None:
            break
        client = hop
    return str(client)
