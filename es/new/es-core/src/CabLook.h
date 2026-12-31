#pragma once
#ifndef ES_CORE_CAB_LOOK_H
#define ES_CORE_CAB_LOOK_H

#include <cstdlib>
#include <fstream>
#include <string>

// The folder ReplayMachine is in
inline std::string cabKit()
{
	const char* kit = getenv("CAB_KIT");
	return kit ? kit : "/home/pi/cabkit";
}

// The small letters. A cabinet can have letters of its own.
inline std::string cabSmallFont()
{
	const std::string own = cabKit() + "/theme/art/own.ttf";
	return std::ifstream(own) ? own : cabKit() + "/theme/art/Tiny5.ttf";
}

// theme/look.txt, written by look.py before the menu starts: where the strip, the button hints and the message go
// (lines from the top, of 320), whether the message clears its whole line, how far the first row moves up, how bright
// the menu is in percent, and who may change favorites
struct CabLook
{
	float strip = 26, hint = 296, popup = 3, clear = 1, up = 1, bright = 100;
	bool pages = true; // whole pages, or row by row
	int fav = 0; // changing favorites: 0 anyone, 1 with the PIN, 2 nobody
	static const CabLook& get()
	{
		static CabLook look;
		return look;
	}
private:
	CabLook()
	{
		std::ifstream f(cabKit() + "/theme/look.txt");
		float s, h, p, c, u, b;
		if (f >> s >> h >> p >> c >> u >> b && b >= 30 && b <= 100) { strip = s; hint = h; popup = p; clear = c; up = u; bright = b; int l; if (f >> l && l >= 0 && l <= 2) fav = l; if (f >> l) pages = l != 0; }
	}
};

#endif // ES_CORE_CAB_LOOK_H
