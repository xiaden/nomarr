# The shared dataset plan

Nomarr started as an attempt to bring back what [AcousticBrainz](https://acousticbrainz.org/) set out to do: an open description of how music sounds, built by the people who own it. AcousticBrainz [closed in 2022](https://blog.metabrainz.org/2022/02/16/acousticbrainz-making-a-hard-decision-to-end-the-project/), partly because what it collected was not detailed enough to train better models on.

Nomarr already keeps the detail that was missing: what its models heard every few seconds of each song. The plan is to let people pool it, so that the mood models can be improved with more music than one person owns.

**Nothing of this exists in 1.0, and Nomarr sends us nothing.** It only contacts the services you connect (Navidrome, Lidarr), Spotify and Deezer when you import a playlist, and Wikipedia and Wikidata for the description of a genre.

When sharing arrives:

- It is off until you turn it on, and Nomarr works the same without it.
- It would share each song's audio fingerprint, its embeddings (the numbers the models make from the sound) and its music tags such as artist, title and genre. Never audio, file names or folder names.
- The page where you turn it on will show what is sent, and the terms the data is shared under, before anything leaves your server.

Thoughts and objections are welcome in an [issue](https://github.com/xiaden/nomarr/issues), better now than after it is built.
