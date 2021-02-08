#!/usr/bin/env python
# -*- coding: utf-8 -*-

import errno
import os
import shutil
import sys
import textwrap
import threading
import time
import zipfile

import bs4
import requests
from colorama import Fore, Style
from prettytable import PrettyTable

import give_console_width

encoding = "utf8"

# App title
TITLE = f"{Style.BRIGHT + Fore.GREEN}YIFY Subtitles Downloader{Style.RESET_ALL}"

# Author
AUTHOR = "By Camilo Martínez M."

# Console width of the current/active console.
CONSOLE_WIDTH = give_console_width.main()

ROOT_URL = "https://www.yts-subs.com"
SEARCH_URL = ROOT_URL + "/search/"

# Characters for better looking console application
OK = f"[{Style.BRIGHT + Fore.GREEN}+{Style.RESET_ALL}]"
ERROR = f"[{Style.BRIGHT + Fore.RED}x{Style.RESET_ALL}]"
DONE = f"{Fore.GREEN}Done{Style.RESET_ALL}"
SUCCESS = "\x1b[5;30;42m" + "Subtitles stored succesfully in " + \
    "Downloads folder!" + "\x1b[0m"


def _clear() -> None:
    """Clears the console."""
    if os.name == "nt":
        _ = os.system("cls")  # For windows.
    else:
        _ = os.system("clear")  # For mac and linux (here, os.name is 'posix').


def _animated_loading(string_before: str = "") -> None:
    """Animates characters to simulate loading.

    Args:
        blank_spaces (int): Blank spaces to put before the animation. Defaults
                            to 0.
    """
    chars = "/—\|"
    for char in chars:
        sys.stdout.write("\r" + string_before + char)
        time.sleep(.1)
        sys.stdout.flush()


def _center_wrap(text: str, cwidth: int = 80, **kw) -> str:
    """Centers a text.

    Args:
        text (str): Text to center.
        cwidth (int): Wanted width. Defaults to 80.
        **kw: Arguments of textwrap.wrap

    Returns:
        str: Centered text.
    """
    lines = textwrap.wrap(text, **kw)
    return "\n".join(line.center(cwidth) for line in lines)


def _show_title() -> None:
    """Shows a headline (title + author) for the program."""
    print("~" * CONSOLE_WIDTH + "\n")
    print(_center_wrap(TITLE, cwidth=CONSOLE_WIDTH, width=50) + "\n")
    print(" " * (CONSOLE_WIDTH - len(AUTHOR)) +
          f"{Style.BRIGHT + Fore.BLUE}" + AUTHOR + f"{Style.RESET_ALL}")
    print("~" * CONSOLE_WIDTH)
    print()


def _get_user_entries() -> tuple:
    """Gets the information of the movie the user is interested in.

    Returns:
        tuple: Name of movie, language code.
    """
    movie_name = input(f"{OK} What movie can I help you with? > ")

    code_lang = input(f"{OK} What language? (es/de/en, Default: en) > ")
    while code_lang not in ["es", "en", "de"]:
        code_lang = input(
            f"{ERROR} I'm sorry, I didn't get that (es/de/en, " "Default: en) > "
        ).strip()
        if code_lang == "":
            code_lang = "en"

    return movie_name, code_lang


def _create_url(movie_name: str, code_lang: str) -> str:
    """Creates the correct url to look for the movie.

    Args:
        movie_name (str): Name of movie.
        code_lang: Language code; 'en', 'es' or 'de'.

    Returns:
        str: Correct url.
    """
    words = movie_name.split()
    url = SEARCH_URL
    for i, word in enumerate(words):
        if i == 0:
            url += word
        else:
            url += "%20" + word

    return url


def _get_movie_elements(url: str) -> tuple:
    """Gets the movie elements (tag objects) in YifySubtitles.

    Args:
        url (str): Website url.

    Returns:
        tuple: List of web elements corresponding to years, list of web
               elements corresponding to the movies, the soup.
    """
    res = requests.get(url)  # Generates a request to the created url.

    try:
        res.raise_for_status()
    except:
        print()
        print(f"{ERROR} I'm sorry, there was an error loading the movies.")
        raise SystemExit

    soup = bs4.BeautifulSoup(res.text, features="html.parser")

    movie_elements = soup.select("a[href] > div > h3.media-heading")
    extra_elements = soup.select(
        "li > div > a[href] > div > " "span.movinfo-section")
    year_elements = []
    imdb_elements = []

    # Parsing year_elements
    for extra_element in extra_elements:
        if "year" in extra_element.getText():
            year_elements.append(extra_element)
        elif "IMDB" in extra_element.getText():
            imdb_elements.append(extra_element)

    return year_elements, movie_elements, imdb_elements, soup


def _list_of_available_movies(
    year_elements: list, movie_elements: list, imdb_elements: list
) -> list:
    """Prints the table of available movies.

    Args:
        year_elements (list): Web elements of the movies' release years.
        movie_elements (list): Web elements of the movies' names.
        imdb_elements (list): Web elements of the movies' IMDB scores.

    Returns:
        list: List of possible indexes/positions for a movie. Each movie is 
              numbered from 1 to len(movies)-1.
    """
    table = PrettyTable(["Index", "Movie", "Year", "IMDB Score"])

    table.align["Movie"] = "l"

    possible_positions = [str(i) for i in range(len(movie_elements) + 1)]
    for i, movie in enumerate(movie_elements):
        raw_str = movie.getText()
        new_str = raw_str.replace('"', "").strip()
        year_str = year_elements[i].getText().replace("year", "").strip()
        imdb_str = imdb_elements[i].getText().replace("IMDB", "").strip()
        table.add_row([str(i + 1), new_str, year_str, imdb_str])

    print(table.get_string())
    print()
    return possible_positions


def _sort_imdb_scores(
    year_elements: list, movie_elements: list, imdb_elements: list
) -> tuple:
    """Sorts the year, movie and IMDB web elements according to the IMDB score.

    Args:
        year_elements (list): Web elements of the movies' release years.
        movie_elements (list): Web elements of the movies' names.
        imdb_elements (list): Web elements of the movies' IMDB scores.

    Returns:
        tuple: year, movie and IMDB web elements in sorted order (according to
               IMDB score).
    """
    year_elements, movie_elements, imdb_elements = zip(
        *sorted(
            zip(year_elements, movie_elements, imdb_elements),
            key=lambda x: x[2].getText().replace("IMDB", "").strip()
            + "-"
            + x[0].getText().replace("year", ""),
            reverse=True,
        )
    )

    return year_elements, movie_elements, imdb_elements


def _get_position_from_list(possible_positions: list) -> int:
    """Gets the position of the movie the user wants from the list of 
    available movies.

    Args:
        possible_positions (list): List of possible indexes/positions for a 
                                   movie. Each movie is numbered from 1 to 
                                   len(movies)-1.

    Returns:
        int: Chosen movie (as an index).
    """
    position = input(f"{OK} Index of the movie you want > ")
    while position not in possible_positions:
        position = input(
            f"{ERROR} That is not on the previous list. Repeat > ")

    return position


def _actual_movie_information(
    movie_position: int, movie_elements: list, year_elements: list
):
    """Retrieves the information of the chosen movie.

    Args:
        movie_position (int): Chosen movie as an index.
        movie_elements (list): Web elements of the movies' names.
        year_elements (list): Web elements of the movies' years.

    Returns:
        tuple: Name of movie, web element of chosen movie, chosen movie 
               release year.
    """
    element_position = movie_position
    selected_movie_element = movie_elements[int(element_position) - 1]
    movie_year = year_elements[int(
        element_position) - 1].getText().replace("year", "")
    raw_str = selected_movie_element.getText()
    new_str = raw_str.replace('"', "")
    new_str_list = new_str.split()
    movie_name = ""
    for i in new_str_list:
        movie_name += i + " "

    return movie_name, selected_movie_element, movie_year


def _number_of_subtitles():
    """Gets the number of subtitles the user wants to download.

    Returns:
        Number of subtitles to download.
    """
    subtitles_number = input(
        f"{OK} How many subtitles do you want to " "download? > ")
    repeat = True
    while repeat:
        try:
            if int(subtitles_number) >= 1:
                repeat = False
            else:
                subtitles_number = input(
                    f"{OK} That's not possible. Repeat > ")
        except:
            subtitles_number = input(
                f"{OK} I didn't quite get that. Repeat > ")

    return subtitles_number


def _get_subtitle_elements(
    soup: bs4.BeautifulSoup,
    code_lang: str,
    selected_movie_element: bs4.element.Tag,
    language: str,
) -> tuple:
    """Gets the information of each most downloaded subtitle of the movie 
    the user specified.

    Args:
        soup (bs4.BeautifulSoup): Complete soup.
        code_lang (str): Selected language code.
        selected_movie_element (bs4.element.Tag): Web element of selected 
                                                  movie.
        language (str): Selected language code turned to actual language name.

    Returns:
        tuple: List of web elements of the subtitles of the desired language,
               number of subtitles, updated soup.
    """
    all_movie_urls = soup.select(
        "li.media.media-movie-clickable > div.media-body > a[href]"
    )
    url_continuation = ""
    # Finds parent tag that contains the selected movie to get the URL
    for movie_url in all_movie_urls:
        href = movie_url.get("href")
        tmp_element = soup.select(
            'a[href="' + href + '"] > div > h3.media-heading[itemprop]'
        )
        if tmp_element[0].getText() == selected_movie_element.getText():
            url_continuation = href
            break

    # New URL associated with the selected movie
    url = ROOT_URL + url_continuation

    res = requests.get(url)

    try:  # In case there is an error loading the provided URL
        res.raise_for_status()
    except:
        print(
            f"{ERROR} I'm sorry, there was an error loading the subtitles. "
            "Try again later."
        )
        _ = input("")
        raise SystemExit

    soup = bs4.BeautifulSoup(res.text, features="html.parser")

    # Gets the elements that matched the provided chain of tags
    subtitle_elements = soup.select(
        "tr[data-id] > td.flag-cell > " "span.sub-lang")

    new_subtitle_elements = []
    pos = 0
    pos_already_found = False
    # Gets the subtitles that match the selected by the user
    for i, subtitle_element in enumerate(subtitle_elements):
        if subtitle_element.getText().lower() == language:
            if not pos_already_found:
                pos = i + 1
                pos_already_found = True
            new_subtitle_elements.append(subtitle_element)

    subtitle_elements = new_subtitle_elements
    return subtitle_elements, pos, soup


def _get_download_path():
    """Returns the default downloads path for linux or windows."""
    if os.name == "nt":
        import ctypes
        from ctypes import windll, wintypes
        from uuid import UUID

        # ctypes GUID copied from MSDN sample code
        class GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", wintypes.DWORD),
                ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD),
                ("Data4", wintypes.BYTE * 8),
            ]

            def __init__(self, uuidstr):
                uuid = UUID(uuidstr)
                ctypes.Structure.__init__(self)
                (
                    self.Data1,
                    self.Data2,
                    self.Data3,
                    self.Data4[0],
                    self.Data4[1],
                    rest,
                ) = uuid.fields
                for i in range(2, 8):
                    self.Data4[i] = rest >> (8 - i - 1) * 8 & 0xFF

        SHGetKnownFolderPath = windll.shell32.SHGetKnownFolderPath
        SHGetKnownFolderPath.argtypes = [
            ctypes.POINTER(GUID),
            wintypes.DWORD,
            wintypes.HANDLE,
            ctypes.POINTER(ctypes.c_wchar_p),
        ]

        def _get_known_folder_path(uuidstr):
            pathptr = ctypes.c_wchar_p()
            guid = GUID(uuidstr)
            if SHGetKnownFolderPath(ctypes.byref(guid), 0, 0,
                                    ctypes.byref(pathptr)):
                raise ctypes.WinError()
            return pathptr.value

        FOLDERID_Download = "{374DE290-123F-4565-9164-39C4925E467B}"
        return _get_known_folder_path(FOLDERID_Download)
    else:
        home = os.path.expanduser("~")
        return os.path.join(home, "Downloads")


def _get_documents_path():
    """Returns the default my documents path for linux or windows."""
    import ctypes.wintypes

    CSIDL_PERSONAL = 5  # My Documents
    SHGFP_TYPE_CURRENT = 0  # Get current, not default value

    buf = ctypes.create_unicode_buffer(ctypes.wintypes.MAX_PATH)
    ctypes.windll.shell32.SHGetFolderPathW(
        None, CSIDL_PERSONAL, None, SHGFP_TYPE_CURRENT, buf
    )

    return buf.value


def _download_subtitle_to_folder(url: str, folder: str, i: int) -> None:
    """Downloads the subtitle to the specified folder.

    Args:
        url (str): URL of subtitle to download.
        folder (str): Path of folder to store the downloaded subtitle.
        i (int): Number of subtitle.
    """
    # New URL associated with the subtitle
    url = ROOT_URL + url
    res = requests.get(url)  # Generate a request

    try:
        res.raise_for_status()
    except:
        print()
        print(f"{ERROR} I'm sorry, there was an error loading the movies.")
        raise SystemExit

    # Beautifulsoup object
    soup = bs4.BeautifulSoup(res.text, features="html.parser")
    download = soup.select(
        "div.col-xs-12 > " "a.btn-icon.download-subtitle[href]")

    # New URL associated with the subtitle
    newUrl = download[0].get("href")
    res = requests.get(newUrl)  # Generate a request

    try:  # In case there is an error loading the provided URL
        res.raise_for_status()
    except:
        print()
        print(f"{ERROR} I'm sorry, there was an error loading the movies.")
        raise SystemExit  # Quits the program

    zname = os.path.join(folder, "Subtitle" + str(i + 1) + ".zip")
    zfile = open(zname, "wb")
    zfile.write(res.content)
    zfile.close()


def _create_folder_for_subtitles(
    language: str, movie_name: str, movie_year: str
) -> str:
    """Creates a folder to store the subtitles.

    Args:
        language (str): Desired language of subtitles.
        movie_name (str): Name of desired movie.
        movie_year (str): Release year of desired movie.

    Returns:
        str: Folder path.
    """
    formatted_movie_name = " ".join(movie_name.strip().split())
    new_folder = os.path.join(
        _get_download_path(),
        language[0].upper()
        + language[1:]
        + " subtitles for "
        + _check_filename(formatted_movie_name, replace_char="")
        + " ("
        + movie_year.strip()
        + ")"
    )

    try:
        os.mkdir(new_folder)
    except OSError as e:
        if e.errno != errno.EEXIST:
            raise
        pass

    return new_folder


def _download_subtitles(
    soup: bs4.BeautifulSoup,
    language: str,
    subtitles_number: int,
    subtitle_positions: int,
    movie_name: str,
    movie_year: str,
    folder: str,
) -> int:
    """Downloads the subtitles to the created folder.

    Args:
        soup (bs4.BeautifulSoup): Updated soup.
        language (str): Desired language of subtitles.
        subtitles_number (int): Number of subtitles to download.
        movie_name (str): Name of desired movie.
        movie_year (str): Release year of desired movie.
        folder (str): Folder path where the subtitles are to be stored.

    Returns:
        int: Number of subtitles actually downloaded.
    """
    pos = subtitle_positions
    for_loop_broken = False
    for i in range(int(subtitles_number)):
        subtitle_element = soup.select(
            "tbody > tr[data-id]:nth-child("
            + str(pos + i)
            + ") > td.flag-cell > span.sub-lang"
        )
        if subtitle_element[0].getText().lower() != language:
            for_loop_broken = True
            subtitles_number = i
            break

        subtitleurlElement = soup.select(
            "tbody > tr[data-id]:nth-child(" +
            str(pos + i) + ") " "> td > a[href]"
        )[0]
        url = subtitleurlElement.get("href")
        download_process_str = f"{OK} Downloading subtitle " + str(i + 1) + \
            "... "
        subtitle_download_process = threading.Thread(
            name="subtitle_download",
            target=_download_subtitle_to_folder, args=(url, folder, i)
        )
        subtitle_download_process.start()
        while subtitle_download_process.is_alive():
            _animated_loading(string_before=download_process_str)

        print("\r" + download_process_str + DONE)

    if for_loop_broken:
        if i == 1:
            plural = ""
        else:
            plural = "s"

        print(
            f"{ERROR} I'm sorry, I could only download "
            + str(i)
            + " subtitle"
            + plural
            + "."
        )

    return subtitles_number


def _unzip_subtitles(
    subtitles_number: int,
    folder: str,
    movie_name: str,
    year: str,
    code_lang: str
):
    """Unzips the downloaded subtitles.

    Args:
        subtitles_number (int): Number of subtitles actually downloaded.
        folder (str): Folder path where the subtitles were stored.
        movie_name (str): Name of desired movie.
        year (str): Release year of desired movie.
        code_lang (str): Language code of subtitles.
    """
    for i in range(int(subtitles_number)):
        zip_ref = zipfile.ZipFile(
            os.path.join(folder, "Subtitle" + str(i + 1) + ".zip"), "r"
        )
        zip_ref.extractall(os.path.join(folder, "Subtitle" + str(i + 1)))
        zip_ref.close()

    i = 0
    j = 0
    for j in range(int(subtitles_number)):
        zipdata = zipfile.ZipFile(
            os.path.join(folder, "Subtitle" + str(j + 1) + ".zip"), "r"
        )
        zipinfos = zipdata.infolist()

        for zipinfo in zipinfos:
            old_file = os.path.join(
                folder, "Subtitle" +
                str(j + 1), _check_filename(zipinfo.filename)
            )
            new_file = os.path.join(
                folder,
                "Subtitle"
                + str(i + 1)
                + "_"
                + code_lang
                + "_"
                + ".".join(_check_filename(movie_name.strip().split()))
                + "("
                + year.strip()
                + ").srt",
            )

            try:
                os.replace(old_file, new_file)
            except:
                new_file = os.path.join(
                    folder,
                    "Subtitle"
                    + str(i + 1)
                    + "_"
                    + code_lang
                    + "_"
                    + _check_filename(movie_name.strip().split()[0])
                    + "("
                    + year.strip()
                    + ").srt",
                )
                os.replace(old_file, new_file)

            i += 1

        zipdata.close()

    for i in range(int(subtitles_number)):
        os.remove(os.path.join(folder, "Subtitle" + str(i + 1) + ".zip"))
        shutil.rmtree(os.path.join(folder, "Subtitle" +
                                   str(i + 1)), ignore_errors=True)


def _check_filename(raw: str, replace_char: str = "_") -> str:
    """Returns a clean string after deleting unwanted characters.

    Args:
        raw (str): Original string.
        replace_char (str): Character to replace forbidden characters with.

    Returns:
        str: Valid string.
    """
    if type(raw) is list:
        result = []
        for raw_str in raw:
            result.append(_check_filename(raw_str))
        return result
    else:
        new = raw.strip()
        unwanted_characters = '\\/:*?"<>|'
        for unwanted_character in unwanted_characters:
            new = new.replace(unwanted_character, replace_char)

        return new


def main():
    _clear()

    _show_title()

    # Gets the name of the movie and the language the user wants.
    try:
        movie_name, code_lang = _get_user_entries()
    except KeyboardInterrupt:
        print()
        print(f"{OK} Quitting... ")
        time.sleep(0.5)
        raise SystemExit

    # Sets language name
    if code_lang == "de":
        language = "german"
    elif code_lang == "en":
        language = "english"
    else:
        language = "spanish"

    # Creates a valid url for YifySubtitles in order to get a list of available
    # movies whose name match the name provided by the user.
    url = _create_url(movie_name, code_lang)

    # Gets the movie and year tag-elements associated with the created url.
    year_elements, movie_elements, imdb_elements, soup = _get_movie_elements(
        url
    )

    if not movie_elements:
        print(
            textwrap.dedent(
                f"""
                    {ERROR} It seems there are no available movies that match 
                        your entry. I'm sorry.
                """
            )
        )
        _ = input(f"{OK} Press any key to quit...")
        raise SystemExit

    # Sorts the movies in descending order of IMDB scores
    year_elements, movie_elements, imdb_elements = _sort_imdb_scores(
        year_elements, movie_elements, imdb_elements
    )

    # Prints the list of available movies and gets all the possible possible
    # positions associated with them.
    print(f"\n{OK} List of available movies:\n")
    movies_possible_positions = _list_of_available_movies(
        year_elements, movie_elements, imdb_elements
    )

    try:
        # Gets the position of the movie the user actually wants.
        movie_position = _get_position_from_list(movies_possible_positions)

        # Gets the number of subtitles the user wants to download.
        subtitles_number = _number_of_subtitles()
    except KeyboardInterrupt:
        print()
        print(f"{OK} Quitting... ")
        time.sleep(0.5)
        raise SystemExit

    # Gets the actual information associated with the movie the user wants,
    # taken directly from YifySubtitles.
    movie_name, selected_movie_element, movie_year = _actual_movie_information(
        movie_position, movie_elements, year_elements
    )

    # Gets all the subtitle elements available for the movie.
    subtitle_elements, subtitle_positions, soup = _get_subtitle_elements(
        soup, code_lang, selected_movie_element, language
    )

    # Creates a folder to store the subtitles.
    folder = _create_folder_for_subtitles(language, movie_name, movie_year)

    # Downloads the subtitles. Stores the value of subtitles_number in case
    # the amount of subtitles downloaded is less than the number of subtitles
    # the user wants.
    try:
        print()
        subtitles_number = _download_subtitles(
            soup,
            language,
            subtitles_number,
            subtitle_positions,
            movie_name,
            movie_year,
            folder,
        )
    except:
        print(
            textwrap.dedent(
                f"""
                    {ERROR} I'm sorry, I could not download the subtitles. Try
                        again later.
                """
            )
        )
        _ = input(f"{OK} Press any key to quit...")
        raise SystemExit

    # Unzips the subtitles.
    print(f"{OK} Unzipping subtitles... ", end="")

    _unzip_subtitles(subtitles_number, folder,
                     movie_name, movie_year, code_lang)

    print(DONE + "\n")
    print(SUCCESS + "\n")

    try:
        _ = input(f"{OK} Press any key to quit... ")
    except KeyboardInterrupt:
        print(f"{OK} Quitting... ")

    time.sleep(0.25)


if __name__ == "__main__":
    main()
