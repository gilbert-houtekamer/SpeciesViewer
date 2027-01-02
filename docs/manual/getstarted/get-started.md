# Getting started with SpeciesViewer

Most software you download, install and start using. SpeciesViewer works a little
differently. It does not open a folder of pictures; it keeps a collection that
grows over years, organised by species. Before you start, it helps to know what
that means and where your pictures will go. This chapter explains why
SpeciesViewer works this way. Then it shows you a demo on the web and a demo set
to try on your own computer.

## Why SpeciesViewer works this way

### Why I made SpeciesViewer

I wanted a tool that organises my pictures by species, following the scientific
classification, and that publishes the best of them on a website. The AI that is
available today made a much stronger product possible. It suggests a species
name for animals and plants worldwide, and it recommends which pictures to keep
and which to discard. These are only recommendations: you decide.

Just as important to me: during a trip I work on a laptop and start sorting in
the evening. At home I have a large computer with plenty of storage, which I
call BigBoy. The work has to move from one to the other without losing anything.

![On the trip with a laptop, at home with a large computer: the work moves from one to the other. An illustration, made from screenshots of SpeciesViewer with the demo set.](<images/gs-intro-laptop-and-desktop.jpg>)

I started with Adobe Lightroom Classic. It was slow for this work and knows
nothing about species. Later I added Photo Mechanic: fast, but it knows nothing
about biology either, and at the time it could not show a picture at 100%, pixel
for pixel. Moving pictures from the laptop to BigBoy, I often lost metadata on
the way.

For me, SpeciesViewer has replaced that combination. It can crop, to judge the
best framing, but for developing the RAW files I keep and making the final JPG I
rely on DxO PhotoLab.

### A lot of data

A RAW file is 20 to 60 MB. A good day of birding gives 1,000 to 2,500 pictures,
many of them nearly the same. That is 20 GB on a quiet day and up to 150 GB on a
busy one with a fullframe camera. Looking at each picture for just 10 seconds takes about 3 hours for
1,000 pictures. That is why sorting pictures takes so long.

Even a laptop with a 2 TB disk holds no more than a few weeks of birding, or of
insects, or whatever you photograph. So pictures have to move through stages.
This is the usual route.

**During the trip, on the laptop:**

- **Create a trip**: the days of a holiday or a guided tour. For SpeciesViewer a
  trip is mostly a place to keep the metadata (rating and species names)
  you add to the pictures.
- **Read the memory card every evening.** The pictures go into one folder per
  day, under a folder called *Current Pictures*. You will want to discard at
  least half of them.
- **Let the AI do the first pass, it does 3 images per second.**
  - It suggests a species name for every animal or plant it recognises.
  - It groups pictures that are nearly the same: the same bird on the same
    branch within five minutes.
  - It recommends what to discard: pictures that are not sharp, or the
    hundredth picture of that bird on that branch.

  Its suggestions are stored as keywords and colour labels.
- **Check the names.** The AI is good at a duck, but a gull or a warbler often
  needs a human eye.
- **Write a blog**, if you like, with the day's interesting species. SpeciesViewer
  makes the JPGs for it.
- **Discard** the pictures you do not want, as time permits.

**At home, with a large computer:**

- Move the trip to the large computer, with only the pictures you kept.
- Go on naming and culling until you are happy.
- Add the trip to the **master**: the place where all your kept pictures live,
  where your lifers are counted, and where you can thin out over time when you
  have enough egrets.
- Make an **album** of the trip: its story and website, with the pictures taken
  from the master by date.
- Archive or remove the trip. The best RAW files are now in the master.
- Look at your collection in SpeciesViewer's own browsers, or as a website on
  your computer or on the internet.

**With only a laptop** (preferably a recent Mac with Apple silicon, or a powerful
Windows laptop with a good graphics card), the route is the same without the move:

- Go on naming and culling until you are happy.
- Add the pictures you keep, with their information, to the master.
- Archive the RAW files you no longer need on a NAS or an external disk, and
  remove them from the laptop.
- Make an album of the trip, and look at your collection as above.

![A beach full of sanderlings: a good day of birding gives a thousand pictures, many of them nearly the same.](<images/gs-intro-sanderlings.jpg>)

### Fast and slow storage

SpeciesViewer handles a lot of data, and it keeps a collection built up over
years. The pictures of the last days or weeks belong on a fast disk, helped by
caches. Your collection can sit on ordinary storage, and an archive on a NAS.

Most photo programs ask for one thing: a folder of pictures to browse.
SpeciesViewer asks for more places, because a picture passes through several
stages: shot and culled, written up in a trip, kept in your collection. Each
stage has its own place on your disks, and you choose where each one is.

| | Place | What it holds | How long | How big |
|---|---|---|---|---|
| 1 | **Master** | Your collection: the kept pictures, filed by species in a tree that follows the scientific classification (kingdom, class, family …), with their sidecars, the species lists and the master's website | Permanent | The largest place, mostly RAWs: well over 1 TB for twenty years of pictures |
| 2 | **Trips** | One folder per trip: its days, blogs and website. Once you publish, a copy of every published picture — RAW, sidecars and JPG — because the trip's species report is built from them | Until the trip is retired to an album | Small until you publish; then as large as the pictures you published |
| 3 | **Current Pictures** | The RAW files and JPGs from your trip, as you read them off the card, and the JPGs you make; this is where you cull | Your call | Up to hundreds of GB of pictures not culled yet |
| 4 | **Albums** | Trips you have finished: their story and website. The pictures themselves come from the master | Permanent | Small, about 1 % of the master |
| 5 | **Caches** | Previews and data SpeciesViewer has read, kept so it can show things fast | Always there; rebuilt when deleted | Tens of GB for a large master, mostly previews |

You choose the first four in the Setup Checklist, the first time you start
SpeciesViewer. The caches sit on this computer, outside Dropbox, and can be
moved to another disk with File ▸ Manage Caches. By default they are in
`C:\Users\<you>\AppData\Local\SpeciesViewer` on Windows, and in
`~/Library/Application Support/SpeciesViewer` on a Mac.

**Fast disks first.** The caches gain most from the fastest disk, then Current
Pictures, then Trips. The master can sit on a slower disk, or a NAS.

![Where pictures can live: the computer's own SSD, an internal hard disk, an external SSD and a NAS.](<images/gs-intro-storage-levels.jpg>)

**Dropbox** suits the master, trips and albums when you work on more than one
computer, or when you use Dropbox as a backup. The caches never belong there.

**Keeping Current Pictures small.** Once the master holds a trip's pictures,
*Delete Local Files* removes the originals — only those with a copy of the same
size in the master, and permanently, so think first. Or move them to an
archive, such as a NAS, as many photographers do before deleting.

### AI is part of the work, not an extra

After a day outside I want to know two things: how did the pictures come out,
and which species did I see? Before SpeciesViewer had its AI, that meant going
through every picture and adding a name when I remembered it (often the guide's
name for it), while doing the usual culling.

SpeciesViewer changes that. While it reads the memory card, it looks at every
picture:

- it names the species it finds;
- it rates the sharpness;
- it recommends which pictures to keep.

It is not always right; more on that below. But it does this while the card is
being copied: for most of the time, reading the card and the AI run side by
side. A card with 2,561 pictures from one day took about 12 minutes from the
card to a pre-sorted day, with place names added, on my MacBook and on my
Windows computer alike: about 3.5 pictures a second. That was an SD card of
200 MB a second, a good match for both computers. A CFexpress Type B card,
rated at well over 1,000 MB a second, delivers the pictures faster than the AI
can look at them; then the computer sets the pace. On Windows the graphics card
matters most for the AI. And whatever the
card, use a fast card reader on a fast port: a slow one took three times as
long.

You then get a table of the species found. Click a species to see all its
pictures. When you disagree with the AI, you change the name for all of the
pictures or only some. When you agree, you accept it.

Birds are named best, because there are so many pictures of every bird species.
Mammals, butterflies, dragonflies and damselflies come close. Smaller insects are
harder, because the AI has seen far fewer pictures of them.

The AI uses two open models:

- **MegaDetector** finds where the animal is in the picture.
- **BioCLIP 2** says what it is.

To keep the names realistic, it chooses only among the species known from the
picture's country:

- for birds, from eBird's list for that country;
- for other groups, from the species people photographed there on iNaturalist.

![The top of the AI window for one day in Madagascar: what could go, what stays, and the lists the names came from.](<images/gs-intro-ai-window.png>)

### In your own language

The program itself is in English, but the species names and the websites come
in English plus a second language: Dutch, German, French, Spanish, Italian or
Portuguese (Brazil). You choose that language when you create a master. The
viewers show both names, a blog has a page for each language, and the website
comes in both. In a German master a lion is a Löwe: you can type Löwe when you
name a picture, and the German pages of the website say Löwe. For birds, nearly every species has a name in each of these
languages; for mammals and other groups the names come from Wikidata and are
less complete.

### Windows and Mac

SpeciesViewer runs on Windows and on Macs with Apple silicon (M1 or later). Most
of it was written on Windows, yet the Mac is the better platform, especially a
MacBook compared with a Windows laptop.

I travel with an M6 MacBook and work at home on a Windows
computer with two large screens. During a trip I name and cull, but most of the
work waits until I am home. Then I export the trip from the MacBook to the
Windows computer, over an SSD or the network.

![The same master on Windows (left) and on a Mac (right): the album views and the viewers look alike.](<images/gs-01b-windows-and-mac.jpg>)

## The demo on the web

See for yourself: **<https://speciesviewer.com/demo/>**

<img src="images/gs-00-demo-languages.jpg" align="right" width="300"
     alt="The demo's front page: a trip to Kenya and an album of Extremadura, in seven languages.">

The demo holds two small websites that SpeciesViewer generated: a three-day
trip to Kenya and a three-day album of Extremadura. Every species has its own
page, filed under its family, order and class. Every day has a story and a slide
show.

The demo shows birds and a few mammals, but it works the same for any plant or
animal, as long as it has a scientific name.

Each site comes in seven languages: English plus Dutch, German, French, Spanish,
Italian or Portuguese. Pick one and see the species names and the page texts
change. For birds, nearly every species has a name in each of these languages.

This is the website SpeciesViewer makes, not the program itself. To see how the
program works, try it with the demo set.

<br clear="right">

## Try it yourself

The best way to get a feel for SpeciesViewer is to play with real pictures.
So install it, and open the demo set: pictures from my own trips, ready to
use, with nothing to set up. Installing gives you the complete program with a
first **master**: a set of folders that holds trips, albums and the
collection itself. The demo set brings its own master.

### A few words first

Everything in SpeciesViewer happens in one of four places. This table comes
back throughout the manual:

| Scope | Lives in | Owns pictures? | Has a website? | Lifetime |
|---|---|---|---|---|
| **Day** | any `YYYY-MM-DD` folder you point at | The originals, in place | No | As long as you want; it is just a folder you registered |
| **Trip** | `…\trips\<name>db` | A copy of each published picture (RAW, sidecars, JPG); the pictures you cull live in Current Pictures | Yes — `/trips/<slug>` | The working area until its pictures are in the master and an album has taken over; then retired |
| **Master** | `…\naturedb` | **Yes — the permanent store** | Yes — `/nature` | Permanent |
| **Album** | `…\virttrips\<name>` | None — its pages are built from the master | Yes — `/trips/<slug>` | Permanent, cheap |

A *trip* here is two things at once: a real trip, such as a birding holiday,
and in SpeciesViewer the range of days that belong to it, in one country or
close to home.

### Install

SpeciesViewer is free. Download it from <https://speciesviewer.com/>, or
directly from the
[latest release](https://github.com/gilbert-houtekamer/SpeciesViewer/releases/latest).
Nothing is installed in the usual sense: the download is a zip file.

**On Windows**

1. Download `SpeciesViewer-<version>-windows.zip` and unzip it to a folder of
   your own, for example `C:\Programs\SpeciesViewer`. Keep the folder
   together: the program needs the files beside it.
2. Start `SpeciesViewer.exe`. Windows may say *"Windows protected your PC"*,
   because SpeciesViewer has no paid signing certificate. Click
   **More info**, then **Run anyway**.

**On a Mac** (M1 or later)

1. First install ExifTool, the tool SpeciesViewer uses to read and write the
   information inside your pictures. From <https://exiftool.org> choose the
   **MacOS Package**, double-click it and follow the installer. (On Windows it
   comes with SpeciesViewer.)
2. Download `SpeciesViewer-<version>-macos.zip`, double-click it, and drag
   `SpeciesViewer.app` into **Applications**.
3. Double-click it (macOS 15 or later). The first time, the Mac says it was downloaded from the
   internet and asks whether you want to open it: click **Open**.

On the first start SpeciesViewer opens the **Setup Checklist**. For the demo
you don't need it yet: close it. It comes back from **Help ▸ Setup
Checklist** when you set up your own pictures.

![The Setup Checklist: every place and program, with a tick when it is ready.](<images/gs-00b-setup-checklist.jpg>)

<img src="images/gs-00c-ai-models.png" align="right" width="400"
     alt="The AI Models window after the download: everything runs on this computer.">

**The AI models.** The AI is a separate download of about 2.3 GB, done once:
**File ▸ Settings ▸ AI Models…**. A broken download carries on where it
stopped, and after that the AI works without internet. Everything else in
SpeciesViewer works without it, but most of this guide uses the AI, so start
the download now: it can run while you open the demo.

<br clear="right">

### The demo set

The demo set is a 1.35 GB download, *SpeciesViewer Demo v2.zip*, from the
[demo data page](https://github.com/gilbert-houtekamer/SpeciesViewer/releases/tag/demo-data-v2).
The same download works on Windows and on a Mac.

1. **Unzip it** on your computer's own disk, for example in your Pictures
   folder. You get a folder *SpeciesViewer Demo v2* with *Master*, *Trips*,
   *Albums* and *CurrentPictures* inside. (On a Mac, don't use an external
   drive formatted for Windows: macOS then adds hidden "._" files to it.)
2. In SpeciesViewer choose **Master ▸ Masters ▸ Open Master from Folder…**,
   click **Choose Folder…** and choose the folder *SpeciesViewer Demo v2* (or
   the *Master* folder inside it). The window shows what it found: the master, its trips and albums
   folders, and a website on this computer. Click **Open**.
3. SpeciesViewer asks to **restart**. Say yes: it opens again with the demo
   master. The first start reads the whole master once, which takes a little
   longer.
4. Choose **Master ▸ Rebuild Websites…**, leave everything ticked, and start
   it. This makes the demo's website on your own computer, so you can look at
   it in your browser without internet. It takes less than a minute.

![Open Master from Folder: what SpeciesViewer found in the demo folder.](<images/gs-00d-open-master-from-folder.png>)


Your other masters, if you have any, are not touched. You switch between
them in **Master ▸ Masters**. When you are done with the demo,
**Master ▸ Masters ▸ Remove Master…** takes it off the list; it asks first
whether to delete the demo's files too.

The demo set holds four albums (Sri Lanka 2018, Costa Rica 2024, Gambia 2025
and Brazil 2026) and two trips: Madagascar 2026, still a trip so you can try
the steps of a day, and *AI Samples*, with pictures that have no names yet.
Almost all pictures are JPGs; a few RAWs (Sri Lanka and Brazil) show how RAW
files are handled. All folders and settings are done for you, so you can
start right away.

## A first look: the trip Madagascar

Click **Trip** (1) at the top left, then **madagascardb** (2). The Trip
Overview shows the days of this trip.

![The Trip Overview of Madagascar: one row per day.](<images/gs-01-trips-madagascar.png>)

Each row shows a day: the number of **pictures** (one per press of the
shutter) and the number of **JPG files**. For SpeciesViewer a RAW and a JPG are
equally good, but a website needs JPGs. GPS comes later. Click the picture
count of the second day (3).

### The Image Viewer

The Image Viewer shows that day's pictures, one card per picture.

![The Image Viewer: the pictures of 1 November, with their stars and colours.](<images/gs-02-image-viewer.jpg>)

When a picture has a RAW and a (cropped) JPG, you see the JPG. When one RAW has
several JPGs, you see the best of them by its **Rate**: a score made of the
stars and the colour, the size of the JPG and a few more things. Most of the
points come from the stars and colours, so the score is in your hands.

I use the colours like this:

- **Red**: a very special picture.
- **Yellow**: a nice picture.
- **Green**: sharp, shows the animal or plant clearly: a keeper.
- **Blue**: you decided this picture can go.
- **Purple**: the AI suggests this picture can go: it is not sharp, or it is
  one of the 57 pictures of a rare bird sitting still on the same branch.

Every star is worth 15 points in the Rate. A colour counts only when a picture
has no stars yet: red counts as 4 stars, yellow as 2 and green as 1. The AI
adds up to 14 points for how large and how sharp the animal is.

Click a star or a colour on a card to change it; SpeciesViewer remembers it.

At the top right are six coloured squares: the five colours, and grey for "no
colour yet", the state of a picture fresh from the camera. Click one or more
of them to show only the pictures with those colours. Below, only yellow is
shown:

![Only the yellow pictures are shown.](<images/gs-03-colour-filter.png>)

Right of the squares, **✖B** and **✖P** delete all blue or all purple
pictures, after asking. They go to a trash folder beside your pictures, so a
mistake can be undone.

### The Editor

Double-click the first picture. This opens the **Editor**: here you see the
picture's information, change things like the species name, check what the AI
found, and look at the RAW at 100 %.

![The Editor, with its four areas marked 1 to 4.](<images/gs-04b-editor-ai-button.jpg>)


1. **The tabs.** *Sharpness* shows the picture the way the AI and the
   sharpness measurement see it; SpeciesViewer does this even when you never
   asked for the AI. *Fit* shows the whole picture in the window, usually the
   JPG the camera hid inside the RAW. *Camera JPEG* shows that JPG at full size;
   you can zoom with the mouse. The last tab decodes the RAW itself; it cannot
   zoom, but you can move around in it with the mouse and the scroll bars.
2. **What the boxes mean.** The coloured boxes on the picture come from three
   sources: the sharpness measurement, the AI, and the camera's own focus point.
   The legend under the picture says what each colour marks and what was found
   there.
3. **What the AI thinks.** Three bars: how sharp the animal is, how large it is,
   and how sure the AI is of the species, with its three best names. Keep in
   mind that the AI can give the right name at 30 % and a wrong one at 99 %.
4. **The species.** The name, the AI's suggestion as a button (click it to fill
   in the name), and optional details: sex, age, plumage (for birds) and how
   certain you are. Nothing is written until you press **Commit**.

### Cropping and making a JPG

A JPG starts with a crop that frames the animal well. Press **Crop** at the top
right of the Editor. A crop section appears at the top of the right column.

![Cropping in the Editor: the crop section at the top right.](<images/gs-05-crop.jpg>)

Choose a shape: *Original* keeps the camera's own proportions, 4:3 on an
Olympus. Choose landscape or portrait. You can also straighten the horizon.
Drag on the picture to draw the crop, move it, or drag a corner to resize it.
The size of the crop shows under it in white.

**Size** says how large the JPG becomes. *100 %* keeps the pixels of the crop.
You can also ask for a fixed size; here 3240 × 2160. The crop is 3088 × 2059,
smaller than that, so SpeciesViewer warns in orange that the JPG would be
enlarged.

![A fixed JPG size larger than the crop: the warning in orange.](<images/gs-06-crop-too-tight.jpg>)

Press **Apply**, then **Make JPG**. When the picture already has a JPG that Make
JPG made earlier, SpeciesViewer asks whether to replace it or write a new file
beside it. A JPG from PhotoLab or from the camera is never overwritten: Make
JPG leaves it alone and says so.

For the best JPG, press the **PL** button: it opens the picture in DxO PhotoLab,
with your crop already in place.  

![PhotoLab opens with the crop made in SpeciesViewer.](<images/gs-07-photolab-export.jpg>)

When you export from PhotoLab, watch the resize setting in *Export to Disk*:
PhotoLab also enlarges. If SpeciesViewer already set the size, switch
resizing off. For a website, 2000 pixels is plenty; for a small bird it is
often hard enough to get even that from the crop.

Now the picture has two JPGs: one from Make JPG and one from PhotoLab. Right-click
it and choose **Files of this picture…**, or press **J**, to see them with the RAW.
The window says which JPG the website uses. **Compare two JPGs** shows them side by
side, and **Delete this JPG…** moves the one you do not need to the trash.

![Files of this picture: the JPG from Make JPG, the one from PhotoLab, and the RAW with a coloured box for each crop.](<images/gs-07b-files-of-this-picture.png>)

## How the AI works

The AI does two things: it finds the animal in the picture, and it suggests
the species. An ordinary image filter (OpenCV's Laplacian) measures where the
picture is sharp.

The animal is found by
[MegaDetector](https://microsoft.github.io/MegaDetector/), from the Microsoft
AI for Good Lab: an open model made to find animals (and people and vehicles)
in camera-trap pictures. SpeciesViewer uses only the animals.

The coloured boxes in the Sharpness tab:

- **Light blue**: the sharpest parts of the picture, by the image filter. They
  show whether the camera focused on or near the animal.
- **Green**: the animal MegaDetector found. The species is named from what is
  inside this box, and the sharpness is measured there too: *Sharp on the
  animal* under the picture on the right.
- **Orange**: a larger area around the animal, shown at 100 % on the right.
- **Yellow**: where the camera focused. Only a RAW file records it, and only
  from some cameras: OM System and Olympus, Canon, Sony, and a few Nikons
  (where the point is an estimate). A JPG never has it.

When MegaDetector does not find the animal, there is no green box, as in the
picture on the right below. In the AI window, SpeciesViewer then assumes the
frame shows the same animal as the frame just before, when it was taken
seconds later: here it suggests rock nuthatch for every picture of that pose.

![Left: the bird found, in the green box. Right: no bird found, no name.](<images/gs-08-no-animal-found.jpg>)

The species is named by **BioCLIP 2**, from the
[Imageomics Institute](https://imageomics.org/). It learned from the
[*TreeOfLife-200M*](https://huggingface.co/datasets/imageomics/TreeOfLife-200M)
collection: 233 million pictures of 933,798 kinds of plants, animals and fungi.

### RAW or JPG

A RAW has more information, but the AI does not need it. To be fast,
SpeciesViewer looks at the JPG the camera hides inside every RAW. A JPG
has everything the AI uses; only the camera's focus point is missing.

### More than one species

The AI names one species per picture. Below there are two birds: a great
cormorant in the orange box, and a pygmy cormorant, on which the camera
focused (the yellow box). Both are at the same distance, so they are equally
sharp. The AI named the great cormorant.

![Two cormorants: the AI names the great cormorant.](<images/gs-09-two-cormorants.jpg>)

Press **AI: name a part**, draw a box around the pygmy cormorant, and press
Enter. The AI names that bird: pygmy cormorant.

![AI: name a part, around the pygmy cormorant.](<images/gs-10-name-a-part.jpg>)

Click the name you want. It appears in the Species section on the right, and
the AI remembers it for this picture. Nothing is written until you press
**Commit** (or **Set species**).

A landscape full of birds does not stop the AI from picking "the best" one:

![Many birds; the AI picks a northern lapwing of 97 px.](<images/gs-11-landscape-birds.jpg>)

Here it chose a northern lapwing. There are also gadwalls, great cormorants and,
I think, Eurasian wigeons. Useful to prove you saw a species, but not a picture
to show. You decide how small an animal may be before the AI names it:
**Too small below** in the AI window, 250 pixels by default. Sometimes 100
pixels gives a believable name; for some species 300 pixels is not enough.

![The AI window: "Too small below" set to 200 px.](<images/gs-12-minimum-size.jpg>)

### Species and regions

The AI names only species that live in the picture's country. It knows the
country from the picture's GPS, or asks you for it.

- Birds come from eBird's list for that country.
- Other groups come from iNaturalist: the species people photographed there.
  You choose which groups per country in File ▸ Settings ▸ AI species lists;
  for a new country it starts with birds and mammals.

The lists are fetched once, the first time a country needs them, and then work
without internet.

![Settings ▸ AI species lists: what the AI names, per country.](<images/gs-13-species-considered.png>)

When nothing on the list fits, for example a butterfly in a country where you
chose only birds and mammals, the AI looks among everything it knows and says
so. Keep in mind that it knows most insects and plants far less well than birds
and mammals.

The country matters most when species look alike. The house wrens of Europe,
North America and Brazil are three different species that look very much the
same. In this table the same three pictures were named as if taken in each
country. The country decided the name more than the picture did:

![Three wrens, named as if taken in the Netherlands, the US, Brazil, or nowhere.](<images/gs-15-wrens.jpg>)

**Why the place matters.** A wrong place does more than mix up look-alikes. Below
are two southern giraffes from South Africa and a Maasai giraffe from Tanzania.
Said to be taken in Tanzania, one of the southern giraffes became a Maasai
giraffe. Said to be taken in the United States, where no giraffe lives, the
Maasai giraffe became a marabou stork: the AI picked the best it could from the
wrong list.

![Three giraffes, named as if taken in five places.](<images/gs-14-giraffes.jpg>)

So give your pictures a place: the AI can only be as good as the list it
chooses from.

## Your own card

Now let's read a memory card. I cannot read yours, so the demo comes with a
very small one to download:
<https://github.com/gilbert-houtekamer/SpeciesViewer/releases/tag/demo-data-v2>

Unpack it into a temporary folder.

First, where should the pictures go? SpeciesViewer prefers one folder per day,
in a folder per trip, under Current Pictures:

```
<Current Pictures> \ <year> \ <trip name> \ <date>
```

This chapter uses that layout. A layout without the trip folder works too:

```
<Current Pictures> \ <year> \ <date>
```

Then the trip itself says which days belong together.

The demo master already has its folder for trips. Choose **Create Trip** and
call it *CardDemo*, with 20 December 2026 as its day.

Then choose **Read SD-card or Folder…** in the Trips menu. Pick the unpacked
card as the *Card / source folder*. Tick every box except the last one, *Choose
before copying*.

![Read Card or Folder: every box ticked except the last.](<images/gs-16-read-card.png>)

Press **Scan days**: the *SD card* tab finds 15 pictures on 20 December 2026.
Then press **Read** and wait while SpeciesViewer:

- copies the pictures and puts *2026 NL - * in front of each name;
- reads the GPS and looks up the place names;
- lets the AI look at every picture;
- opens the windows to work in.

That fills a large screen. You are not limited to one window, and with more
screens you can spread them out.

![After the read: the AI window, the main window and the Image Viewer.](<images/gs-17-panels.jpg>)

### The AI window

Start with the AI window. Select the greater white-fronted goose (*Anser
albifrons*). The language here is Dutch, so the second column shows the Dutch
name. The button in the third column copies the scientific name, to look the
species up on the web, on Wikipedia for example.

The Image Viewer now shows the three geese: two purple, one yellow. Yellow is
the best picture of this species: sharp and large. Open it in the Editor:

![The goose in the Editor: the camera focused where it should.](<images/gs-18-ai-panel-goose.jpg>)

The yellow box shows that the camera focused where we wanted, and the
sharpest parts (light blue) agree. The AI is not impressed by the sharpness,
mostly because the bird's colours are dull. The 100 % view on the right shows
the human eye that the picture is sharp.

The AI is 77 % sure of greater white-fronted goose, and gives the lesser
white-fronted goose 19 %. They are much alike, but the lesser has a clear white
ring around the eye.

<img src="images/gs-19-name-a-part-goose.png" align="right" width="320"
     alt="AI: name a part on the blurry goose: barnacle goose, 100 %.">

The second picture is interesting too. The AI found just one sharp goose, in
the yellow and green boxes: the camera and the AI agree. The goose in the
middle is out of focus, but you can still ask the AI: press **AI: name a
part**, draw a box around that goose, and press Enter. However blurry, the AI
is sure: a barnacle goose, whose colours are hard to mistake in the
Netherlands.

<br clear="right">

Now that the name is confirmed, press **Name 3**: the name goes on these three
pictures. Some species are only purple: the northern shoveler is not sharp and
too far away. The swan is sharp, but it was a very dark Dutch afternoon.

To accept all suggestions, the names and, as you like, the colours, press
**Accept…**:

![Accept the AI's suggestion: names, purple, green and yellow.](<images/gs-20-accepted.png>)

Nothing is deleted here: purple pictures go only when you delete purple. And
*Undo the last accept* puts everything back.

The colours mean:

- **red**: a very good picture, as you judge it; the AI never gives red. A
  picture of small birds far away, like the sanderlings, can still deserve red.
- **yellow**: the best of this species in this AI run
- **green**: a good picture
- **blue** or **purple**: suggested to delete

With the default settings the AI keeps almost every picture. With *Thin out
very similar pictures* switched on in the AI window, many more of the nearly
identical pictures turn purple:

![Left: the default settings keep almost every picture. Right: with "Thin out" on, many more of the same pictures are marked purple.](<images/gs-20b-thin-out.jpg>)

On second thought, you want to keep the swan. Brighten it a little (+1 on the
slider above the picture) and make it green. You have just overruled the AI.
The AI never overwrites what you chose, though it keeps suggesting its own
name when you disagree.

### GPS and the map

Only the swan had a GPS position. In my case GPS is often missing because I
forget to start the app on my phone. It also happens with the first picture
after switching the camera on, before it has connected. SpeciesViewer usually
notices, and uses the position of a picture taken just after.

Press **Map** at the top left of the Image Viewer. The dots are where pictures
were taken; click one to see its pictures below the map.

![The map of the day: one picture with GPS, ten without.](<images/gs-21-map.jpg>)

To place a picture, SpeciesViewer suggests the last position it knows, here
the swan. Move the red circle to the place as you remember it and press
**Place here**. For the next bird, the crow, SpeciesViewer suggests a place
from the time in between. You usually need to follow the road: we do not fly
as the crow does. You can also drag pictures without GPS onto the map.

![Ten pictures placed; the purple ones are left without GPS.](<images/gs-22-place-here.jpg>)

With the yellow and green pictures placed, you are done: the purple ones go
anyway. On a real day every stop is one place, maybe 50 pictures: select them
together and place them in one go.

Now delete the purple pictures with **✖P**, and confirm.

## Make JPGs

My camera writes only RAWs; yours may write JPGs too. For a blog you need
JPGs. First finish the culling with step 1 of the trip, **Read & Summarize**:

![Read & Summarize, the first step of the day.](<images/gs-23-read-summarize.png>)

Then select the pictures you want in the blog. Press **[** on the first and
**]** on the last to select a block, or right-click a picture and choose *Add
to selection*. Selected pictures get an orange-brown frame. Right-click for
what you can do with all of them at once: set the species or the rating, and
more; see the reference manual.

![Seven pictures selected, with the right-click menu.](<images/gs-24-select-create-jpg.jpg>)

Choose **Create JPG (embedded + crop)**. After a short while SpeciesViewer says
it is done. Run **Read & Summarize** again to add the seven JPGs to the day.

## Write a blog

Step 2, **Write Blog**, can be used now. Press it.

![Write the blog: the text in your own language, with a Translate button.](<images/gs-25-write-blog.png>)

Write the title and the text in your own language, and press the large
**Translate** button for the other language. Here the English tab shows the
translation. Press **Create Blog**, and the blog opens in your browser.

Translating works in both directions, and without any setup, through Google's
free translation page. For better and steadier translations, get a key for
Google's Cloud Translation service and enter it in *File ▸ Settings ▸ Global*,
under *Google Translate key*. Google explains how in
[Set up Cloud Translation](https://cloud.google.com/translate/docs/setup); a key
that may only use the Cloud Translation API is the safest.

![The blog, in Dutch.](<images/gs-26-blog.jpg>)

Click a picture to see it large, with less text around it.

## Publish

Step 3, **Publish Day**, works the same way: click the dot in the *3 Publish
Day* column. Then click **Trip species** in the browser, *Trip soorten* in
Dutch, for an overview of the species you saw:

![All species seen in CardDemo.](<images/gs-27-trip-species.jpg>)

Click the mallard (*wilde eend*) for its page: a female and a male. You could
have said so in the Editor, with *female* and *male*.

Two steps finish the trip:

- **Trips ▸ 4. Make the Blogs Clickable** links the names in the blog to their
  species pages, now that those pages exist.
- **Trips ▸ 5. Manage Trip Publication** (the *Publish Trip* button) puts the
  trip on the site's list of trips.

Now you can click around in your own pictures!

**Your pictures stay yours.** SpeciesViewer is free software (GPL-3), but that
is about the program. Your pictures, your texts and the website you make are
your own, and you don't have to mention SpeciesViewer. If you want your name and
copyright in your pictures, fill them in under *File ▸ Settings ▸ Author &
rights* and tick the box there before you read your card. This works for RAW
pictures; for JPGs, use the Editor. Another box there puts a small line with your
name, such as “Photos © Jan Jansen”, at the foot of every page of your website.

## The master and albums

You have now finished a trip of one day. A real trip often covers two weeks or
so, but one day is enough to show the last part: how the trip goes into the
master, and how it becomes an album with the same pages the trip had.

The **master** is where every picture you want to keep is stored. I keep all my
RAWs and JPGs in it, and this chapter assumes you do too.

An **album** holds no pictures of its own. It is a set of pages built from what
the master holds for a range of dates: here the dates of CardDemo, with its one
day, 20 December 2026. You can make an album by hand, but for a trip that has
just gone into the master it is made for you, when you *retire* the trip.

All of this, from the merge to the album and cleaning up afterwards, happens in
one window: **To Master ▸ Trip to Master Dashboard…**.

![The Trip to Master dashboard for CardDemo: the trip's steps are done, the merge is next.](<images/gs-28-dashboard.png>)

A green tile is done; a blue tile can be done now, or again. *Publish trip* is
done, but stays blue because you can change it later. Grey tiles are not
possible yet.

**Merge Pictures into Master.** The second column puts the trip into the
master. Click the tile, and a window shows the four steps it takes. Press
**Run** to do them in order. For a large trip, steps 3 and 4 can take a while;
if a step fails, the next Run carries on from there.

![Adding the trip's pictures to the master: four steps, all done.](<images/gs-29-merge-into-master.png>)

For our small trip it takes a moment. The tile turns green, and **Retire Trip to
Album** turns blue.

**Retire Trip to Album.** Again it is one button: **Retire to Album**. You can
change the album's title; its web address stays the same as the trip's, because
the blog and pictures are already published there.

![Retire Trip to Album: the album takes over the trip's web address.](<images/gs-30-retire-to-album.png>)

On the website an album looks almost the same as a trip. The difference is that
all of its pictures now come from the master.

## Deleting the pictures and the trip

Once the album is there, you can clean up. Two tiles in the last column do
that. **Both delete for real: there is no trash folder and no way back.**

**Delete Local Files** removes the trip's pictures from Current Pictures, the
copies you read from the card. First it compares every file with the master,
and only a file with an exact copy in the master can go. The window shows what
it found before anything happens; nothing is deleted until you press
**Delete N files**. If you want to keep the complete set of pictures, in an
archive for example, don't run this step.

![Delete Local Files: 25 files of 9 pictures are confirmed in the master.](<images/gs-31-delete-local-files.png>)

**Delete Trip** removes the trip's own folder: the working copy SpeciesViewer
used for the blog, the website and the steps. That is always safe once the
merge is done and the album works.

## Pictures you already have

So far the pictures came from a card. Pictures already on your disk work too,
as long as SpeciesViewer can find the days. It keeps a trip's pictures in
**one folder per day**, named after its date as year-month-day, inside a
folder for the trip:

```
D:\CurrentPictures\2026\2026 Extremadura\2026-04-06\
D:\CurrentPictures\2026\2026 Extremadura\2026-04-07\
```

A day folder may hold RAW files, JPGs or both. Lightroom Classic often uses
this layout already.

Create a trip with **Trips ▸ Create Trip…** and choose the trip folder under
*Your pictures*. When it finds the day folders, the orange text says so:

![Create Trip with an existing folder: "Exists, 8 day folders — this trip will use them."](<images/gs-32-create-trip-existing.png>)

Your day folders may also be named your own way, like `17-03-2016`,
`2016_03_17` or `20160317 Monteverde`. SpeciesViewer recognises the date in
the name, checks it against the dates the pictures were taken, and offers
**Use my day folders as they are**. Nothing is renamed or moved.

When a trip's pictures are all in one folder, without day folders,
SpeciesViewer offers **Copy these pictures into the trip…**. After *Create
Trip*, a window copies your pictures into a new folder for the trip, sorted
into days by the date they were taken. Your own folder stays as it is.

![Create Trip with a folder without day folders: the orange warning, and the button to copy the pictures into the trip.](<images/gs-33-create-trip-no-days.png>)

From there it works as with a card: open a day in the Image Viewer, and press
**AI…** in the Trip Overview to let the AI look at the pictures.

**On the Mac:** pictures in the Apple **Photos** app are not in folders that
SpeciesViewer can read. Export them to a folder first (in Photos: *File ▸
Export ▸ Export Unmodified Original…*), then use that folder. The first time
SpeciesViewer opens your Pictures or Documents folder, or an external disk, the
Mac asks whether it may: click **Allow**.

## Congratulations

You have worked through the whole of Getting Started, and you have a good idea
of what SpeciesViewer can do. It is only a part of the program. The reference
manual takes you further, and **F1** opens the help for the window you are in.
When you get stuck, write to support@speciesviewer.com.

When something does not work the way you expect, please send a screenshot with
your mail. It says more than a description: the whole window, or the whole
screen when more windows are involved. Mark what you mean with a circle or an
arrow if you like, and tell what you did just before. Mention Windows or Mac,
and the version number in the title bar of the main window. With that I can
usually see what happened, and fix it.
