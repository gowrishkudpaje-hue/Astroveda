"""Small offline gazetteer used when online geocoding is unavailable.

Coordinates are city-centre values rounded to ~0.01° (about 1 km), which is
well within the precision needed for an ascendant (1 km east/west shifts the
ascendant by roughly 2-3 arc-seconds of time). Users can always correct the
latitude/longitude manually.
"""

from __future__ import annotations

# name, state, country, lat, lon, tz
PLACES: list[tuple[str, str, str, float, float, str]] = [
    ("New Delhi", "Delhi", "India", 28.61, 77.21, "Asia/Kolkata"),
    ("Mumbai", "Maharashtra", "India", 19.08, 72.88, "Asia/Kolkata"),
    ("Pune", "Maharashtra", "India", 18.52, 73.86, "Asia/Kolkata"),
    ("Nagpur", "Maharashtra", "India", 21.15, 79.09, "Asia/Kolkata"),
    ("Kolkata", "West Bengal", "India", 22.57, 88.36, "Asia/Kolkata"),
    ("Chennai", "Tamil Nadu", "India", 13.08, 80.27, "Asia/Kolkata"),
    ("Madurai", "Tamil Nadu", "India", 9.93, 78.12, "Asia/Kolkata"),
    ("Coimbatore", "Tamil Nadu", "India", 11.02, 76.96, "Asia/Kolkata"),
    ("Tiruchirappalli", "Tamil Nadu", "India", 10.79, 78.70, "Asia/Kolkata"),
    ("Salem", "Tamil Nadu", "India", 11.66, 78.15, "Asia/Kolkata"),
    ("Tirunelveli", "Tamil Nadu", "India", 8.71, 77.76, "Asia/Kolkata"),
    ("Thanjavur", "Tamil Nadu", "India", 10.79, 79.14, "Asia/Kolkata"),
    ("Bengaluru", "Karnataka", "India", 12.97, 77.59, "Asia/Kolkata"),
    ("Mysuru", "Karnataka", "India", 12.30, 76.64, "Asia/Kolkata"),
    ("Mangaluru", "Karnataka", "India", 12.91, 74.86, "Asia/Kolkata"),
    ("Udupi", "Karnataka", "India", 13.34, 74.75, "Asia/Kolkata"),
    ("Hubballi", "Karnataka", "India", 15.36, 75.12, "Asia/Kolkata"),
    ("Belagavi", "Karnataka", "India", 15.85, 74.50, "Asia/Kolkata"),
    ("Kalaburagi", "Karnataka", "India", 17.33, 76.83, "Asia/Kolkata"),
    ("Puttur", "Karnataka", "India", 12.76, 75.20, "Asia/Kolkata"),
    ("Hyderabad", "Telangana", "India", 17.39, 78.49, "Asia/Kolkata"),
    ("Warangal", "Telangana", "India", 17.97, 79.59, "Asia/Kolkata"),
    ("Visakhapatnam", "Andhra Pradesh", "India", 17.69, 83.22, "Asia/Kolkata"),
    ("Vijayawada", "Andhra Pradesh", "India", 16.51, 80.65, "Asia/Kolkata"),
    ("Tirupati", "Andhra Pradesh", "India", 13.63, 79.42, "Asia/Kolkata"),
    ("Guntur", "Andhra Pradesh", "India", 16.31, 80.44, "Asia/Kolkata"),
    ("Thiruvananthapuram", "Kerala", "India", 8.52, 76.94, "Asia/Kolkata"),
    ("Kochi", "Kerala", "India", 9.93, 76.27, "Asia/Kolkata"),
    ("Kozhikode", "Kerala", "India", 11.26, 75.78, "Asia/Kolkata"),
    ("Thrissur", "Kerala", "India", 10.53, 76.21, "Asia/Kolkata"),
    ("Kannur", "Kerala", "India", 11.87, 75.37, "Asia/Kolkata"),
    ("Ahmedabad", "Gujarat", "India", 23.02, 72.57, "Asia/Kolkata"),
    ("Surat", "Gujarat", "India", 21.17, 72.83, "Asia/Kolkata"),
    ("Porbandar", "Gujarat", "India", 21.64, 69.61, "Asia/Kolkata"),
    ("Jaipur", "Rajasthan", "India", 26.91, 75.79, "Asia/Kolkata"),
    ("Jodhpur", "Rajasthan", "India", 26.24, 73.02, "Asia/Kolkata"),
    ("Lucknow", "Uttar Pradesh", "India", 26.85, 80.95, "Asia/Kolkata"),
    ("Varanasi", "Uttar Pradesh", "India", 25.32, 82.97, "Asia/Kolkata"),
    ("Prayagraj", "Uttar Pradesh", "India", 25.44, 81.85, "Asia/Kolkata"),
    ("Kanpur", "Uttar Pradesh", "India", 26.45, 80.33, "Asia/Kolkata"),
    ("Agra", "Uttar Pradesh", "India", 27.18, 78.01, "Asia/Kolkata"),
    ("Ujjain", "Madhya Pradesh", "India", 23.18, 75.78, "Asia/Kolkata"),
    ("Bhopal", "Madhya Pradesh", "India", 23.26, 77.41, "Asia/Kolkata"),
    ("Indore", "Madhya Pradesh", "India", 22.72, 75.86, "Asia/Kolkata"),
    ("Patna", "Bihar", "India", 25.59, 85.14, "Asia/Kolkata"),
    ("Bhubaneswar", "Odisha", "India", 20.30, 85.82, "Asia/Kolkata"),
    ("Guwahati", "Assam", "India", 26.14, 91.74, "Asia/Kolkata"),
    ("Chandigarh", "Chandigarh", "India", 30.73, 76.78, "Asia/Kolkata"),
    ("Amritsar", "Punjab", "India", 31.63, 74.87, "Asia/Kolkata"),
    ("Dehradun", "Uttarakhand", "India", 30.32, 78.03, "Asia/Kolkata"),
    ("Srinagar", "Jammu and Kashmir", "India", 34.08, 74.80, "Asia/Kolkata"),
    ("Panaji", "Goa", "India", 15.49, 73.83, "Asia/Kolkata"),
    ("Raipur", "Chhattisgarh", "India", 21.25, 81.63, "Asia/Kolkata"),
    ("Ranchi", "Jharkhand", "India", 23.34, 85.31, "Asia/Kolkata"),
    ("Colombo", "Western Province", "Sri Lanka", 6.93, 79.86, "Asia/Colombo"),
    ("Kathmandu", "Bagmati", "Nepal", 27.72, 85.32, "Asia/Kathmandu"),
    ("Singapore", "", "Singapore", 1.35, 103.82, "Asia/Singapore"),
    ("Dubai", "Dubai", "United Arab Emirates", 25.20, 55.27, "Asia/Dubai"),
    ("London", "England", "United Kingdom", 51.51, -0.13, "Europe/London"),
    ("New York", "New York", "United States", 40.71, -74.01, "America/New_York"),
    ("San Francisco", "California", "United States", 37.77, -122.42, "America/Los_Angeles"),
    ("Toronto", "Ontario", "Canada", 43.65, -79.38, "America/Toronto"),
    ("Sydney", "New South Wales", "Australia", -33.87, 151.21, "Australia/Sydney"),
    ("Kuala Lumpur", "", "Malaysia", 3.14, 101.69, "Asia/Kuala_Lumpur"),
]

ALIASES = {
    "delhi": "New Delhi", "bombay": "Mumbai", "calcutta": "Kolkata", "madras": "Chennai",
    "bangalore": "Bengaluru", "mysore": "Mysuru", "mangalore": "Mangaluru", "trivandrum": "Thiruvananthapuram",
    "cochin": "Kochi", "calicut": "Kozhikode", "allahabad": "Prayagraj", "benares": "Varanasi",
    "trichy": "Tiruchirappalli", "vizag": "Visakhapatnam", "hubli": "Hubballi", "belgaum": "Belagavi",
    "gulbarga": "Kalaburagi", "trichur": "Thrissur", "cannanore": "Kannur", "tanjore": "Thanjavur",
}


def search(query: str, limit: int = 8) -> list[dict]:
    q = query.strip().lower()
    if not q:
        return []
    canonical = ALIASES.get(q)
    out = []
    for name, state, country, lat, lon, tz in PLACES:
        n = name.lower()
        if (canonical and name == canonical) or n.startswith(q) or q in n:
            out.append({
                "name": name, "state": state, "country": country,
                "latitude": lat, "longitude": lon, "timezone": tz,
                "display_name": ", ".join(p for p in (name, state, country) if p),
                "source": "offline_gazetteer",
            })
    out.sort(key=lambda r: (not r["name"].lower().startswith(q), r["name"]))
    return out[:limit]
