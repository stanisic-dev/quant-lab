# Security

quant-lab runs locally and reads public market data. It holds no credentials and places no orders.

The parts with a real attack surface:

- **Downloaded archives.** Files from data.binance.vision are verified against the published SHA-256
  before they are cached or parsed. Only the first member of each zip is read, as CSV.
- **Reports.** Study data is embedded as JSON with `</` escaped and rendered through text nodes or
  escaped strings; reports make no network requests.
- **Pre-registration files** are trusted local input.

Please report a vulnerability privately to stanisic.dev@gmail.com rather than in a public issue.
I aim to answer within a week.
