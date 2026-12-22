/*
  HarmonyHub Synth, first version: 8 buttons + one octave knob.
  Start here if you are building the synth for the first time,
  then move on to harmony_synth.ino for all five knobs.

  8 buttons -> D2 .. D9, speaker -> D10, octave knob -> A0
*/

const int buttonPins[] = {2,3,4,5,6,7,8,9};
const int buzzerPin = 10;
const int octavePot = A0;

const float notes[] = {
  261.63, // Sa
  293.66, // Re
  329.63, // Ga
  349.23, // Ma
  392.00, // Pa
  440.00, // Dha
  493.88, // Ni
  523.25  // Sa
};

void setup()
{
  for(int i = 0; i < 8; i++)
  {
    pinMode(buttonPins[i], INPUT_PULLUP);
  }

  pinMode(buzzerPin, OUTPUT);
}

void loop()
{
  int potValue = analogRead(octavePot);

  float octaveMultiplier;

  if(potValue < 341)
  {
    octaveMultiplier = 0.5;   // Low octave
  }
  else if(potValue < 682)
  {
    octaveMultiplier = 1.0;   // Normal octave
  }
  else
  {
    octaveMultiplier = 2.0;   // High octave
  }

  bool notePlaying = false;

  for(int i = 0; i < 8; i++)
  {
    if(digitalRead(buttonPins[i]) == LOW)
    {
      tone(buzzerPin, notes[i] * octaveMultiplier);

      notePlaying = true;
      break;
    }
  }

  if(!notePlaying)
  {
    noTone(buzzerPin);
  }
}
