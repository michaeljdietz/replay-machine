#pragma once
#ifndef ES_CORE_CAB_KEYS_H
#define ES_CORE_CAB_KEYS_H

#include <SDL_events.h>
#include <SDL_timer.h>
#include <cstdlib>
#include <fstream>
#include <string>

// cab: the menu's own look at 1P Start + stick (settings, all games / favorites). volume.py normally acts after 0.7 seconds; if it doesn't, the menu
// does it itself after 1.2. While 1P Start is held the stick doesn't move the selection.
// 1P Start and the stick within a second count as held together, even when 1P Start drops out again
class CabKeys
{
public:
	static CabKeys& get() { static CabKeys k; return k; }

	bool key(int sym, bool down) // true: not for the menu
	{
		if (sym == SDLK_1) { if (down && !mStart) { mFrom = SDL_GetTicks(); mSeen = true; if (mWay && mFrom - mSince < 1000) mPair = true; } mStart = down; if (!down && !mPair) mWay = 0; return false; }
		const int way = sym == SDLK_UP ? 'U' : sym == SDLK_DOWN ? 'D' : sym == SDLK_5 ? mCoin : 0; // the driver sends its coin key for one of the two
		if (way && !down && way == mWay) { mWay = 0; mPair = false; }
		if (way && down && way != mWay && !(mStart && SDL_GetTicks() - mFrom > 2000)) { mWay = way; mSince = SDL_GetTicks(); mPair = near(); } // held together: the stick may come 2 seconds later, like in volume.py
		static const int buttons[3] = { SDLK_z, SDLK_x, SDLK_a };
		if (down && near() && !mDone && mSetup >= 0 && !mGame.empty() && SDL_GetTicks() - mFrom <= 2000 && (sym == buttons[mSetup] || (sym == SDLK_ESCAPE && mSetup == mExit)))
		{
			mDone = true; // 1P Start + play: the features of the game under the cursor, see gameset.py
			std::ofstream(dir() + "/cab-config-game") << mGame << std::endl;
			quit();
			return true;
		}
		if (down && near() && !mDone)
			for (int i = 0; i < 2; i++) // 1P Start + button: another order, another grouping, see CabView.h
				if (mView[i] >= 0 && (sym == buttons[mView[i]] || (sym == SDLK_ESCAPE && mView[i] == mExit)))
				{
					mAsked = i + 1;
					return true;
				}
		return down && near() && (way || sym == SDLK_LEFT || sym == SDLK_RIGHT);
	}

	void tick()
	{
		if (!(mStart || mPair) || !mWay || mDone || SDL_GetTicks() - mSince < 1200)
			return;
		mDone = true;
		if (mWay == mSettings)
			std::ofstream(dir() + "/cab-settings-open").close();
		else
		{
			std::string now;
			std::ifstream(dir() + "/cab-mode") >> now;
			std::ofstream(dir() + "/cab-mode") << (now == "simple" ? "full" : "simple");
		}
		std::ofstream(dir() + "/cab-menu-did-it").close(); // for the log
		quit();
	}

	int asked() { const int a = mAsked; mAsked = 0; return a; } // 1 = sort, 2 = group

	void setGame(const std::string& path) { mGame = path; } // the one under the cursor, empty = a category

	static std::string dir()
	{
		const char* d = getenv("CAB_SHM");
		return d ? d : "/dev/shm";
	}

private:
	bool near() const { return mStart || (mSeen && SDL_GetTicks() - mFrom < 1000); }
	void quit()
	{
		SDL_Event e;
		SDL_zero(e);
		e.type = SDL_QUIT;
		SDL_PushEvent(&e);
	}

	CabKeys()
	{
		const char* kit = getenv("CAB_KIT");
		std::ifstream f(std::string(kit ? kit : "/home/pi/cabkit") + "/theme/keys.txt"); // written by look.py: which way opens the settings, which way is the coin
		char s, c;
		if (f >> s >> c) { mSettings = s == 'U' ? 'U' : 'D'; mCoin = c == 'D' ? 'D' : 'U'; }
		if (f >> s >> c) { mSetup = s >= '0' && s <= '2' ? s - '0' : -1; mExit = c - '0'; }
		if (f >> s >> c) { mView[0] = s >= '0' && s <= '2' ? s - '0' : -1; mView[1] = c >= '0' && c <= '2' ? c - '0' : -1; }
	}
	std::string mGame;
	int mSetup = -1, mExit = -1, mView[2] = { -1, -1 }, mAsked = 0;
	int mSettings = 'D', mCoin = 'U', mWay = 0;
	bool mStart = false, mDone = false, mSeen = false, mPair = false;
	Uint32 mSince = 0, mFrom = 0;
};

#endif // ES_CORE_CAB_KEYS_H
