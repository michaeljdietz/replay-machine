#pragma once
#ifndef ES_APP_GUIS_GUI_CAB_PIN_H
#define ES_APP_GUIS_GUI_CAB_PIN_H

#include "components/ImageComponent.h"
#include "renderers/Renderer.h"
#include "resources/Font.h"
#include "CabLook.h"
#include "GuiComponent.h"
#include "InputConfig.h"
#include "Sound.h"
#include "Window.h"
#include <sys/stat.h>
#include <cmath>
#include <cstdlib>
#include <ctime>
#include <functional>

// cab: asks for the PIN before a favorite is changed. Stick up / down = digit, left / right = place. The PIN itself is only known to lock.py
class GuiCabPin : public GuiComponent
{
public:
	static std::string kit() { const char* k = getenv("CAB_KIT"); return k ? k : "/home/pi/cabkit"; }
	static std::string file() { const char* d = getenv("CAB_SHM"); return std::string(d ? d : "/dev/shm") + "/cab-unlocked"; }
	static bool open() // the right PIN counts for two minutes after the last favorite
	{
		struct stat s;
		if (stat(file().c_str(), &s) != 0 || std::abs((double) (time(nullptr) - s.st_mtime)) > 120)
			return false;
		if (std::system(("touch " + file()).c_str())) {}
		return true;
	}

	GuiCabPin(Window* window, const std::function<void()>& done) : GuiComponent(window), mDone(done), mHint(window)
	{
		mSmall = Font::get(8, cabSmallFont());
		mBig = Font::get(16, kit() + "/theme/art/PressStart2P.ttf");
		setSize((float) Renderer::getScreenWidth(), (float) Renderer::getScreenHeight());
	}

	bool input(InputConfig* config, Input input) override
	{
		if (input.value == 0)
			return true;
		mIdle = 0;
		mNote = "";
		if (config->isMappedLike("up", input)) mDigit[mAt] = (mDigit[mAt] + 1) % 10;
		else if (config->isMappedLike("down", input)) mDigit[mAt] = (mDigit[mAt] + 9) % 10;
		else if (config->isMappedLike("left", input)) mAt = (mAt + 3) % 4;
		else if (config->isMappedLike("right", input)) mAt = (mAt + 1) % 4;
		else if (config->isMappedTo("b", input)) { delete this; return true; }
		else if (config->isMappedTo("a", input))
		{
			if (mAt < 3) { mAt++; return true; }
			std::string t;
			for (int d : mDigit) t += (char) ('0' + d);
			if (std::system(("python3 " + kit() + "/lock.py check " + t).c_str()) == 0)
			{
				const std::function<void()> done = mDone;
				delete this;
				done();
				return true;
			}
			Sound::cab("back");
			if (++mWrong >= 5) { delete this; return true; }
			mNote = "THAT IS NOT IT";
			mAt = 0;
			for (int& d : mDigit) d = 0;
		}
		return true;
	}

	void update(int deltaTime) override
	{
		GuiComponent::update(deltaTime);
		mIdle += deltaTime;
		if (mIdle > 30000)
			delete this;
	}

	void render(const Transform4x4f& /*parentTrans*/) override
	{
		Renderer::setMatrix(Transform4x4f::Identity());
		const float x = 40, y = 104, w = 160, h = 112;
		Renderer::drawRect(x, y, w, h, 0xFF5AAAFF, 0xFF5AAAFF);
		Renderer::drawRect(x + 1, y + 1, w - 2, h - 2, 0x000000FF, 0x000000FF);
		text(mSmall, mNote.empty() ? "PIN TO CHANGE FAVORITES" : mNote, 120, y + 10, 0xFFC531FF);
		for (int i = 0; i < 4; i++)
		{
			const float bx = x + 16 + i * 34, by = y + 36;
			Renderer::drawRect(bx, by, 26.0f, 34.0f, i == mAt ? 0xFFC531FF : 0x46284EFF, i == mAt ? 0xFFC531FF : 0x46284EFF);
			Renderer::drawRect(bx + 1, by + 1, 24.0f, 32.0f, 0x1B0F1EFF, 0x1B0F1EFF);
			if (i == mAt)
			{
				for (int k = 0; k < 4; k++) // which way the stick changes it
				{
					Renderer::drawRect(bx + 13 - k - 1, by - 8 + k, 2.0f * k + 2, 1.0f, 0xFFF1DCFF, 0xFFF1DCFF);
					Renderer::drawRect(bx + 13 - k - 1, by + 41 - k, 2.0f * k + 2, 1.0f, 0xFFF1DCFF, 0xFFF1DCFF);
				}
				text(mBig, std::string(1, (char) ('0' + mDigit[i])), bx + 13.5f, by + 6, 0xFFFFFFFF);
			}
			else if (i < mAt)
				Renderer::drawRect(bx + 10, by + 14, 6.0f, 6.0f, 0xFFF1DCFF, 0xFFF1DCFF); // already set: nobody can read it over your shoulder
		}
		mHint.setImage(kit() + (mAt < 3 ? "/theme/art/hint-next.png" : "/theme/art/hint-done.png")); // the play button in its color, made by controls.py
		mHint.setResize(240, 16);
		mHint.setPosition(0, y + 86);
		mHint.render(Transform4x4f::Identity());
	}

private:
	void text(const std::shared_ptr<Font>& f, const std::string& t, float center, float top, unsigned int color)
	{
		TextCache* c = f->buildTextCache(t, std::floor(center - f->sizeText(t).x() / 2), top, color);
		f->renderTextCache(c);
		delete c;
	}
	std::function<void()> mDone;
	ImageComponent mHint;
	std::shared_ptr<Font> mSmall, mBig;
	std::string mNote;
	int mDigit[4] = { 0, 0, 0, 0 };
	int mAt = 0, mWrong = 0, mIdle = 0;
};

#endif // ES_APP_GUIS_GUI_CAB_PIN_H
