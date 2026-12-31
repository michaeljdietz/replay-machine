#pragma once
#ifndef ES_APP_CAB_VIEW_H
#define ES_APP_CAB_VIEW_H

#include "CabKeys.h"
#include "FileData.h"
#include "utils/FileSystemUtil.h"
#include <algorithm>
#include <cstdlib>
#include <fstream>
#include <map>
#include <sstream>
#include <vector>

// cab: which grouping of the games is on screen (own categories, publisher, year ...) and in which order. cab_sync.py writes view.txt next to the list;
// what a player changes with the buttons is in /dev/shm/cab-view and lasts until the cab is switched off.
// Category folders are called NN-GROUPING.NAME; the ones without a dot (Favorites, Greatest Hits, A to Z, Experimental) are always there
class CabView
{
public:
	static CabView& get() { static CabView v; return v; }

	bool ready() const { return !mTypes.empty(); }

	bool visible(FileData* f) const
	{
		if (!ready() || f->getType() != FOLDER)
			return true;
		const std::string t = typeOf(f->getPath());
		return t.empty() || t == mShow;
	}

	// everything below the top gets its order. Called whenever the menu sorts by itself
	void apply(FileData* root)
	{
		load(root);
		if (!ready())
			return;
		for (FileData* f : root->getChildren())
			if (f->getType() == FOLDER)
				sortOne(f);
	}

	void sortOne(FileData* folder)
	{
		if (!ready())
			return;
		auto own = mOwn.find(Utils::FileSystem::getFileName(folder->getPath()));
		const std::string how = own == mOwn.end() ? mSort : own->second;
		folder->cabSort([how](const FileData* a, const FileData* b)
		{
			const std::string& x = a->metadata.get("sortname");
			const std::string& y = b->metadata.get("sortname");
			if (how == "own")
				return x < y;
			if (how == "pop")
			{
				const double p = atof(a->metadata.get("rating").c_str()), q = atof(b->metadata.get("rating").c_str());
				if (p != q)
					return p > q;
			}
			if (how == "year")
			{
				const int c = a->metadata.get("releasedate").compare(b->metadata.get("releasedate"));
				if (c)
					return c < 0;
			}
			return (x.size() > 4 ? x.substr(4) : x) < (y.size() > 4 ? y.substr(4) : y);
		});
	}

	std::string nextSort()
	{
		mSort = mSort == "pop" ? "az" : mSort == "az" ? "year" : "pop";
		save();
		return mSort == "pop" ? "popularity" : mSort == "az" ? "name" : "year";
	}

	std::string nextShow()
	{
		size_t i = 0;
		while (i < mTypes.size() && mTypes[i].first != mShow)
			i++;
		i = i + 1 < mTypes.size() ? i + 1 : 0;
		mShow = mTypes[i].first;
		save();
		return mTypes[i].second;
	}

	bool several() const { return mTypes.size() > 1; }

	bool grouped(FileData* f) const { return !typeOf(f->getPath()).empty(); }

private:
	static std::string typeOf(const std::string& path)
	{
		const std::string n = Utils::FileSystem::getFileName(path);
		const size_t a = n.find('-'), b = n.find('.');
		return a == std::string::npos || b == std::string::npos || b < a ? "" : n.substr(a + 1, b - a - 1);
	}

	void load(FileData* root)
	{
		if (mLoaded)
			return;
		mLoaded = true;
		std::ifstream f(Utils::FileSystem::getParent(root->getPath()) + "/view.txt");
		std::string line;
		while (std::getline(f, line))
		{
			std::istringstream s(line);
			std::string k, v, rest;
			s >> k >> v;
			std::getline(s >> std::ws, rest);
			if (k == "show") mShow = v;
			else if (k == "sort") mSort = v;
			else if (k == "type") mTypes.push_back(std::make_pair(v, rest));
			else if (k == "own") mOwn[rest] = v;
		}
		std::string show, sort;
		std::ifstream(CabKeys::dir() + "/cab-view") >> show >> sort;
		for (auto& t : mTypes)
			if (t.first == show)
				mShow = show;
		if (sort == "pop" || sort == "az" || sort == "year")
			mSort = sort;
	}

	void save() { std::ofstream(CabKeys::dir() + "/cab-view") << mShow << " " << mSort << std::endl; }

	bool mLoaded = false;
	std::string mShow = "mine", mSort = "pop";
	std::vector<std::pair<std::string, std::string>> mTypes;
	std::map<std::string, std::string> mOwn;
};

#endif // ES_APP_CAB_VIEW_H
