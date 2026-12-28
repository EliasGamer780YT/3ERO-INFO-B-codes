const int NUM_PUESTOS = 4;

// Pines de los sensores (Trig / Echo)
const int trigPins[NUM_PUESTOS] = {2, 4, 6, 8};
const int echoPins[NUM_PUESTOS] = {3, 5, 7, 9};

// configuracion de la distancia real del carrito al sensor
const int DISTANCIA_OCUPADO = 7;
const int MUESTRAS = 3;

void setup() {
  Serial.begin(9600);

  for (int i = 0; i < NUM_PUESTOS; i++) {
    pinMode(trigPins[i], OUTPUT);
    pinMode(echoPins[i], INPUT);
  }
}

long medirDistanciaSimple(int trigPin, int echoPin) {
  digitalWrite(trigPin, LOW);
  delayMicroseconds(2);
  digitalWrite(trigPin, HIGH);
  delayMicroseconds(10);
  digitalWrite(trigPin, LOW);

  long duracion = pulseIn(echoPin, HIGH, 30000);
  if (duracion == 0) return 999;
  return (duracion * 0.0343) / 2;
}

long medirDistanciaFiltrada(int trigPin, int echoPin) {
  long suma = 0;
  int validas = 0;

  for (int m = 0; m < MUESTRAS; m++) {
    long d = medirDistanciaSimple(trigPin, echoPin);
    if (d > 1 && d < 400) {
      suma += d;
      validas++;
    }
    delay(15);
  }

  if (validas == 0) return 999;
  return suma / validas;
}

void loop() {
  String trama = "";

  for (int i = 0; i < NUM_PUESTOS; i++) {
    long dist = medirDistanciaFiltrada(trigPins[i], echoPins[i]);
    bool ocupado = (dist < DISTANCIA_OCUPADO);

    trama += ocupado ? "1" : "0";

    if (i < NUM_PUESTOS - 1) {
      trama += ",";
    }

    delay(70); // Evitar ecos cruzados entre sensores cercanos
  }

  Serial.println(trama); // Ej: 1,0,0,0
  delay(250);
}
