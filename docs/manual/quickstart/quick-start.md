# SpeciesViewer — Quick Start

![SpeciesViewer: an African pygmy-goose](images/duck.jpg)

## You want to give SpeciesViewer a try

You have read on [speciesviewer.com](https://speciesviewer.com/) what SpeciesViewer does, and
you have downloaded the version for Windows or for the Mac (Apple silicon, M1 or later). How
to install it is in *Read me first*, which comes with the download.

Almost everything SpeciesViewer does is described in the reference manual. It helps to read
at least its chapter *Concepts*; chapters 4 (Trips) and 10 (Viewers) help too.

This Quick Start is for anyone who has a collection of nature pictures and wants to get an
impression of what SpeciesViewer can do for them. We hope you will tell us what you find, so
that SpeciesViewer becomes useful to more photographers, next to the tools they already use.

## Getting ready

The first choice is where your **master collection** goes (*Master ▸ Masters*): the folder
where the best pictures of every species will live. For a first try the master needs little
space, but a master with 10,000 or more RAW files takes a lot of space.

Next, set the folders and the programs SpeciesViewer works with. *Help ▸ Setup Checklist…*
shows what is needed and what is optional. DxO PhotoLab is not required: use any program you
like to make the best JPGs from your camera's RAW files. SpeciesViewer can make JPGs itself,
but as far as we know it cannot compete with the commercial programs.

![The Setup Checklist: the master collection, the folders, ExifTool, DxO PhotoLab and the AI models, each with a tick when it is ready.](images/qs-164042.jpg)

If you use Lightroom Classic, your pictures are probably in folders like the
"2026 Extramadura" trip in the Lightroom screenshot below: one folder for the trip, and in it
one folder per day.

![Lightroom Classic: the trip "2026 Extramadura" in D:\CurrentPictures\2026, with a folder for each day.](images/qs-164911.jpg)

### How SpeciesViewer expects your folders

SpeciesViewer keeps the pictures of a trip in **one folder per day**, and each day folder is
named after its date, written as year-month-day: `2026-04-06`. The trip folder is the one
that holds the day folders:

```
D:\CurrentPictures\2026\2026 Extramadura\2026-04-06\
D:\CurrentPictures\2026\2026 Extramadura\2026-04-07\
```

A day folder may hold RAW files, JPGs or both.

If your folders look different — all pictures of a trip in one folder, or day folders named
another way, like `06-04-2026` or `2026-04-06 Monfragüe` — SpeciesViewer does not see the
pictures, and the trip looks empty. You do not need to rearrange anything yourself. In
*Create Trip*, choose your own folder under *Your pictures*: SpeciesViewer sees that it has
no day folders and offers **Copy these pictures into the trip…**. Click it, and the trip
gets a new folder of its own. After *Create Trip*, a window opens that copies your pictures
into that new folder, sorted into days by the date they were taken. Your own folders stay as
they are; you make a copy in a new folder that you can safely experiment with.

![Create Trip with a pictures folder that has no day folders: the orange warning says the trip will look empty, with the button to copy the pictures into the trip.](images/qs-create-trip-no-days.png)

**On the Mac:** pictures in the Apple **Photos** app are not in folders that SpeciesViewer
can read. Export them to a folder first (in Photos: *File ▸ Export ▸ Export Unmodified
Original…*), then read that folder as above. Also, the first time SpeciesViewer opens your
Pictures or Documents folder, or an external disk, the Mac asks whether it may: click
**Allow**. If you clicked *Don't Allow*, the folder looks empty to SpeciesViewer; you can
change that in *System Settings ▸ Privacy & Security ▸ Files and Folders*.

Now create a **trip** (*Trips ▸ Create Trip…*): the days of a holiday or a guided tour, like
the "2026 Extramadura" trip in Lightroom. In the example below the trip is called "Spain",
and its pictures come from `D:\CurrentPictures\2026\2026 Extramadura`. A web address is filled
in too; you only need it once you publish a website. We recommend that you start with a
website on your own computer: in *File ▸ Settings ▸ Global*, under *Website and publishing*,
choose **On this computer**. Nothing is uploaded then, and you can look at the website in your
browser.

![Create Trip: the trip "Spain" from 6 to 13 April 2026, using the existing Lightroom Classic folder D:\CurrentPictures\2026\2026 Extramadura.](images/qs-172232.jpg)

In this example the folder already exists, as the orange text shows: *Exists, 8 day folders —
this trip will use them.*

## Reading from a folder that already exists

The main window now shows the **Trip Overview** with the days of the trip. Double-click the
*Pictures* count of a day. After a few seconds the **Image Viewer** opens, with the pictures
in time order. When your pictures have GPS positions, each one shows its place — town,
province or state, and country.

Now click **AI…** (the fifth button on the top row). The AI looks at every picture: how sharp
it is, and — when it is sure enough — which species it shows. In general, birds and mammals
are named quite accurately when the country is known. The AI takes the country from the
pictures' GPS positions; when no picture of the day has one, SpeciesViewer asks you which
country to use.

![AI — this day: a summary of what could go and a table of the species found, next to the Image Viewer with the AI's name on each picture.](images/qs-180741.jpg)

Review the suggestions species by species, using the table: click a species, and its pictures
are shown.

When you believe the name is right for all of them, select them all with Ctrl+A, right-click
and choose *Set species…*. The AI's suggestion is offered: click it, and click *Commit* to
confirm the species. You can also do this for a part of the pictures instead of all of them.

When you do not agree with the AI, remember that the part of the picture the AI looked at
matters a lot. In the Editor you can choose that part yourself, which can give a much better
answer — especially with insects and reptiles. Use **AI: name a part** (top right in the
Editor) and draw a square around the animal. Keep in mind that an AI tends to give an answer,
even when it should not. In this example a gull far away was named a Caspian gull (pontische
meeuw); with a square drawn around the gull, the answers are quite different.

![AI: name a part, in the Editor: for the whole picture the AI said Caspian gull (88 %); for the square around the gull it says great black-backed gull (90 %).](images/qs-191233.jpg)

In the end the decision is yours. And as we gain experience, the default settings will get
better.

After the AI has run, each picture has a thin coloured frame: **green** for a good picture,
**yellow** for the best of each species, and **purple** for a picture that could go (out of
focus, for example). With the default settings almost all pictures are kept (left in the
picture below); with *Thin out: also too many of the same* switched on (right), many more of
the same pictures turn purple.

![Left: the default settings keep almost every picture. Right: with "Thin out" on, many more of the same pictures are marked purple.](images/qs-192513.jpg)

The colours and species from the AI are only suggestions. **Accept…** writes the colours and
species you choose. The colours mean:

- **red** — a very good picture
- **yellow** — the best of this species in this AI run
- **green** — a good picture
- **blue** or **purple** — suggested to delete

You delete with the blue and purple buttons at the top right of the Image Viewer. A delete is
never final: the pictures are kept in a trash folder until you empty it, from within
SpeciesViewer.

## Reading from a card or a folder

You can also read pictures straight from your memory cards, so that you have a clean new copy
to try things on. Use *Trips ▸ Read Card or Folder…*, as shown below. For a folder of your
own that is not organised in day folders, use *Copy these pictures into the trip…* in
*Create Trip* instead (see [How SpeciesViewer expects your folders](#how-speciesviewer-expects-your-folders)):
it leaves your folder exactly as it is, while a read from a card keeps two small files of
its own on the card.

![Read Card or Folder: from the card J:\DCIM into the trip's pictures folder, with the AI looking at the pictures while they are copied.](images/qs-173439.jpg)

Depending on your cards and the speed of your computer, there is enough waiting time while
copying for the AI to look at each day as soon as it has been read.

## What a trip can do

We have seen how pictures are read and how the AI helps with the boring part. When you have a
first selection for a day, run the step **1. Read & Summarize** for that day. The files it
writes make other functions work, in particular *Trip Species Viewer* and *Species per Day…*.

The **Trip Species Viewer** shows one species over all the days of the trip, so you can
compare the pictures and give them the colour that says how much you like them. As in the
Image Viewer, you can do everything here: give a rating, have second thoughts about the
species, or look closely at a picture in the Editor. The Editor has many ways to look at a
picture; see below.

![The Editor's Sharpness tab: a lesser white-fronted goose, with the sharpest tiles, the spot, the camera's AF point and the animal the AI found, and the spot at 100 % on the right.](images/qs-203828.jpg)

The **Sharpness** tab shows the picture large, with coloured squares: the sharpest tiles
(blue), *the spot* where the eye goes (orange, shown at 100 % on the right), the camera's AF
point (yellow) and the animal the AI found (green). That green square is what the AI used to
name the species; here it is 99 % sure it is a lesser white-fronted goose (dwerggans).

The panel on the right shows more: the picture's file and the files that go with it, the
place, the key camera data, and more.

**Species per Day…** shows the birds and other species seen on every day of the trip. It
also checks that every species has at least one JPG. That matters, because only JPGs can be
printed or shown on a website.

## Publish

Once *1. Read & Summarize* has run for a day, you can write its **blog**: a web page with your
text and the pictures you made JPGs of. As the picture below shows, a day without JPGs cannot
have a blog yet — here 2026-11-22, which has no JPGs.

![The Trip Overview with the steps of each day (1 Read & Summarize, 2 Write Blog, 3 Publish Day), and the Configure Blog Post window with its Dutch and English text. The day 2026-11-22 has no JPGs, so it cannot have a blog yet.](images/qs-084103.jpg)

The blog window has a page for Dutch text and a page for English text. You only need to fill
in one: **Translate to English** lets Google translate it for you. Or the other way around. 
This works without
anything else, through Google's free translation page. For better and more reliable
translations, get a key for Google's Cloud Translation service and enter it in
*File ▸ Settings ▸ Global*, under *Google Translate key*. Google explains how to get one in
[Set up Cloud Translation](https://cloud.google.com/translate/docs/setup); a key that may
only use the Cloud Translation API is the safest.

The last step is **3. Publish Day**: it puts the day on your website — on your own computer or
on your web server, whichever you chose. Once published, the day is frozen. To make more
changes, use **Reset Trip** (the button at the top right in the picture above); it resets the
whole trip, not one day.

## Next steps

You can use SpeciesViewer simply as an addition to the program you already use: make a trip
for each holiday or outing, and never merge the trip into your master. Your pictures then
stay where they are.

When you do merge a trip into the master, the master gets its own copy of the pictures you
kept. Your original pictures stay where they are, for example in `CurrentPictures`, for as long
as you like. Removing them (*Delete Local Files*) is optional: it only frees space, and only
removes pictures the master already has.

The benefit of merging is that all your pictures become one collection. What you can do with a
trip, you can also do with the whole master. The trip's pages move to an **album**: a
selection of dates from the master, which gives the same pages the trip had.

*To Master ▸ Trip to Master Dashboard…* takes you through the merge step by step, as shown
below.

![The Trip to Master dashboard: the steps of a trip (Read & Summarize, Write Blog, Publish Day), the merge into the master, the album, and cleaning up, each enabled or locked.](images/qs-085931.jpg)

If you made it this far, you are ready for the reference manual.
