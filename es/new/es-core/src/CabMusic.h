#pragma once
#ifndef ES_CORE_CAB_MUSIC_H
#define ES_CORE_CAB_MUSIC_H

#include <cstdlib>
#include <fcntl.h>
#include <string>
#include <unistd.h>

// cab: tells music.py which game somebody rests on. It does the waiting, fading and playing; without it nothing happens here
class CabMusic
{
public:
	static void rest(const std::string& game) // "" = no game
	{
		if (game == last())
			return;
		last() = game;
		send(game);
	}
	static void quiet() { send(""); } // until somebody moves to another game

private:
	static std::string& last() { static std::string s; return s; }
	static void send(const std::string& t)
	{
		const char* d = getenv("CAB_SHM");
		const int fd = open((std::string(d ? d : "/dev/shm") + "/cab-music").c_str(), O_WRONLY | O_NONBLOCK);
		if (fd < 0)
			return;
		const std::string l = t + "\n";
		if (write(fd, l.c_str(), l.size()) < 0) {}
		close(fd);
	}
};

#endif // ES_CORE_CAB_MUSIC_H
