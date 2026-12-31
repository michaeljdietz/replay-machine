#pragma once
#ifndef ES_CORE_CAB_EYE_H
#define ES_CORE_CAB_EYE_H

#include <SDL_timer.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <string>
#include <sys/stat.h>
#include <vector>

// cab: while somebody watches on the phone page (web.py keeps the file cab-eye fresh), leaves a small upright picture of the menu about
// ten times a second, only when it changed. Otherwise one look at a file twice a second
class CabEye
{
public:
	template<typename Read> static void look(int w, int h, const Read& read) // read(buffer): the whole window as RGBA, bottom line first
	{
		static Uint32 next = 0;
		static std::vector<unsigned char> all, now, old;
		const Uint32 t = SDL_GetTicks();
		if (t < next && next - t <= 1000) // SDL's clock starts at zero again after every game
			return;
		static const std::string dir = getenv("CAB_SHM") ? getenv("CAB_SHM") : "/dev/shm";
		struct stat s;
		if (stat((dir + "/cab-eye").c_str(), &s) != 0 || time(nullptr) - s.st_mtime > 3)
		{
			next = t + 500;
			old.clear();
			return;
		}
		next = t + 100;
		all.resize((size_t) w * h * 4);
		now.resize(240 * 320 * 3);
		read(all.data());
		for (int y = 0; y < 320; y++) // the window lies on its side: its lines are the picture's columns, right to left from the top
		{
			const int c = (2 * y + 1) * w / 640;
			unsigned char* o = &now[y * 720];
			for (int x = 0; x < 240; x++, o += 3)
				memcpy(o, &all[((size_t) ((2 * x + 1) * h / 480) * w + c) * 4], 3);
		}
		if (now == old)
			return;
		FILE* f = fopen((dir + "/cab-screen.new").c_str(), "wb");
		if (!f)
			return;
		const bool ok = fwrite(now.data(), 1, now.size(), f) == now.size();
		if (fclose(f) == 0 && ok && rename((dir + "/cab-screen.new").c_str(), (dir + "/cab-screen").c_str()) == 0)
			old = now;
	}
};

#endif // ES_CORE_CAB_EYE_H
