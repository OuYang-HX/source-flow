#pragma once
#include <string>
inline constexpr auto TODAY = "今日简报";
inline std::string badge(const std::string& value) {
    return "【" + value + "】";
}
